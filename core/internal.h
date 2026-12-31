/* internal.h - what the files of the core share among themselves. Apps use carplay_core.h only. */
#pragma once
#include "carplay_core.h"
#include "util.h"

/* ---- log.c ---- */
extern const core_app *core;
typedef struct { int cs[8]; } lock;                    /* CRITICAL_SECTION */
#define lock_init(l) InitializeCriticalSection(l)
#define lock_in(l) EnterCriticalSection(l)
#define lock_out(l) LeaveCriticalSection(l)
HANDLE thread_start(const char *name, DWORD (*fn)(void *), void *arg, DWORD stack, int priority);     /* 251: normal; smaller is more urgent */
void *dll_function(HANDLE dll, const char *name);      /* with a line in the log if it is not there */
HANDLE dll_load(const char *name);
extern void *(*copy_fast)(void *, const void *, size_t);    /* the unit's own memcpy */
void touch_stack(int pages);                           /* before a function with large frames runs on a thread */

/* ---- trace.c: the way of each picture on an IHU 3.0, for the log ---- */
enum { PATH_CAME, PATH_IN, PATH_OUT, PATH_SKIPPED, PATH_DRAW, PATH_SEEN, PATH_FINGER, PATH_WINDOW, PATH_DISK, PATH_DISK_DONE, PATH_BACK, PATH_WAY, PATH_DRAW_OLDER, PATH_UNEVEN };      /* it has come from the iPhone; gone into the
                                                        * decoder; come out of it; made way for a newer one; is drawn; is on the screen. A finger; Mjolnir's own window is drawn; the log is written to the disk. BACK: the
                                                        * call into the decoder has come back; WAY: another way of drawing; DRAW_OLDER: like DRAW, but not the newest one; UNEVEN: right after SEEN, the movement up to
                                                        * that one was too short or too long for the time it took, see ways.c */
void trace(int what);                                  /* from any thread, never waits */
void trace_stamp(const void *eight);                   /* the time that comes with a picture, before PATH_CAME */
void trace_size(unsigned bytes);                       /* of the same picture */
void trace_watch(u32 now, int last);                   /* judges and writes; carplay.c's thread */
static inline u32 screen_steps(u32 ms) { enum { REFRESHES = 60 }; return (ms * REFRESHES + 500) / 1000; }      /* how many refreshes of the screen that is */

/* ---- ways.c: which picture an IHU 3.0 draws next, and when; and how evenly the movement goes on with that ----
 * NEWEST: the newest one, at once. SECOND: the second one after the last, so that each step of the movement is as long as the others. ORDER: each one, in their order; for direct.c, which is quick
 * enough for that. */
enum { WAY_NEWEST, WAY_SECOND, WAY_ORDER, WAY_COUNT };
int ways_now(void);
void ways_change(int to);
void ways_end(void);
void ways_anew(void);
void ways_in(unsigned came, unsigned due);             /* a picture goes into the decoder: when it came, when it is to be seen (the same: not known) */
void ways_refused(void);
unsigned ways_out(unsigned now);                       /* one comes out: its number */
void ways_seen(unsigned no, unsigned now);
int ways_many(unsigned now);                           /* 1: more come out of the decoder than with a map */

/* ---- direct.c: on an IHU 3.0, a picture straight into the display ---- */
enum { DIRECT_NOT, DIRECT_REFUSED, DIRECT_SOON, DIRECT_ON, DIRECT_SLOW };      /* REFUSED: tried, and it is not to be; SOON: it is compared first; SLOW: it works, but not for each refresh of the screen */
extern volatile int direct_state;
void direct_want(int on);                              /* any thread, at any time */
/* The rest is for the thread that draws. ours: is the video plane still ours? closely: the display itself is asked, too */
typedef int (*plane_ours)(int closely);
void direct_begin(void);                               /* before the first picture of a renderer */
void direct_end(void);                                 /* after the last one: how it went goes into the log */
/* a picture lies at `at`. readable: may so many bytes be read there? */
void direct_check(void *renderer, u32 at, int (*readable)(const u8 *, u32), plane_ours ours);      /* the renderer has just taken that one: is it the same directly? */
int direct_draw(void *renderer, u32 at, plane_ours ours);      /* 1: it is seen at the next refresh; 0: the renderer is to draw it; -1: the plane has gone meanwhile, and so the picture is of no use */
u32 direct_rest(void);                                 /* so many ms after the last one a draw is to begin that is to be seen at the refresh after the next; 0: the renderer draws */
u32 direct_seen(plane_ours ours);                      /* waits for that. When it was; 0: it is not known */

/* ---- carplay.c ---- */
extern u32 picture_left;                               /* ms until the picture that picture_way.push gets is to be seen, as the iPhone wants it; 0: late already, or not said */
void carplay_on(int place);                            /* PLACE_... Only in full view are touches passed on */
int dipo_peek(u32 at, void *to, u32 n), dipo_poke(u32 at, const void *from, u32 n);      /* DiPO.exe's memory */
HANDLE dipo_process(void);
extern u32 dipo_ui;                                    /* see places.ui */
int has_mark(const wchar_t *name);                     /* a file of that name in data */
void keep_mark(const wchar_t *name, int on);
void map_mark(int rate);                               /* remembers it for the next start; 0: off */
void map_asking(int on);                               /* the same while an iPhone is asked for a whole picture of the map */
void carplay_rate(void);                               /* way->fps() gives another number now: for the iPhone's next connection */
u32 carplay_keys(void);                                /* whole pictures of the middle screen so far */
void map_trying(int on);                               /* a mark while an iPhone connects: does the unit go down with it? */

/* ---- into.c: what runs inside DiPO.exe (inside.c). On carplay.c's thread ---- */
enum { INTO_CLOSED = -2, INTO_OTHER };                 /* it cannot be written; another library. That stays so until DiPO.exe has started anew */
extern u32 into_at;                                    /* where its memory is there; 0: nowhere yet */
extern int into_has_map;                               /* 1: this library is one that it can do the map with */
int into_ready(u32 now);                               /* as often as you like. 1: it is there, and in the library's present server; 0: not yet; below 0: INTO_... */
u32 into_room(u32 bytes);                              /* more memory there */
void into_gone(void);

/* ---- pinch.c ---- */
extern volatile int pinch_wakes;                       /* 1: the two below have something to do */
void pinch_beat(u32 now, int session);                 /* on carplay.c's thread */
void pinch_look(void);                                 /* on the thread for the fingers */
void pinch_gone(void), pinch_remembered(void);

/* ---- map.c ---- */
void map_beat(u32 now, int session);                   /* on carplay.c's thread */
void map_gone(void);
void map_was_on(int rate);
int map_gap(void);                                     /* ms from one picture on the driver display to the next, at least */
void dim_watch(u32 came, u32 decoded, u32 drawn);      /* how the middle screen does, each a second */

/* ---- map_video.c: as video.c below ---- */
extern volatile int map_failed, map_lost;              /* map_lost: a whole picture is needed */
extern volatile unsigned map_pictures;
extern unsigned map_ms;
void map_start(int width, int height, int crop_x, int crop_y, int crop_w, int crop_h);
void map_push(const u8 *p, u32 n, u32 ts, int config);
int map_room(void);
void map_stop(void);
const u8 *map_look(const u8 **uv, int *w, int *h);     /* the newest picture. display.c's thread only; it stays valid until its next call */

/* ---- display.c ---- */
enum { DISPLAY_NONE = -1, DISPLAY_OFF, DISPLAY_MAP };  /* NONE: no other screen that can be drawn on */
extern volatile int display_state;
extern unsigned display_drawn, display_ms;
typedef struct { void *it; u8 *va; u32 at, bytes, about[8]; } piece;      /* memory that the graphics can read too: ours, not cached; where it is; what the unit's EGL wants to know of it */
void pieces_init(void);
int piece_make(piece *p, u32 stride, u32 rows);        /* stride: a multiple of 64 */
void piece_end(piece *p);
void display_crashed(void);                            /* the car's own picture back, before anything else */
void display_show(int what);

/* ---- convert.c ---- */
void row_colours(u32 *to, const u8 *y, const u8 *uv, int n);
void row_mixed(u8 *to, const u8 *u, const u8 *v, int n);

/* ---- video.c ---- */
extern volatile int video_failed;                      /* 1: the decoder cannot be had */
void video_start(int width, int height, int crop_x, int crop_y, int crop_w, int crop_h);     /* a new stream */
void video_push(const u8 *p, u32 n, u32 ts, int config);
int video_room(void);                                  /* how many more video_push takes now */
void video_stop(void);
void video_closed(void);                               /* waits until it is */
void map_closed(void);

/* ---- how the middle screen's pictures are decoded and shown. One for each kind of unit; carplay.c knows no more of it than this ---- */
typedef struct {
  int under;                                           /* 1: it shows them under the window and by itself, and in full view only: carplay_plane. It has the camera's own surface then, so it is let go of before the camera comes */
  int block;                                           /* the sizes that it is told are whole blocks, of this + 1 */
  u32 first_ms;                                        /* how long the first picture may take while pictures come */
  u32 again_ms;                                        /* if `under`: how long the unit's own player has to have left the ring alone, once that is known */
  int end_rounds;                                      /* how long the app's end waits for the car, in 20 ms */
  void (*start)(int width, int height, int crop_x, int crop_y, int crop_w, int crop_h);     /* a new stream */
  void (*push)(const u8 *p, u32 n, u32 ts, int config);
  int (*room)(void);                                   /* how many more push takes now */
  void (*stop)(void);
  void (*closed)(void);                                /* the app ends: waits until all is given back */
  unsigned (*shown)(void);                             /* pictures that have been on the screen */
  /* only if `under`: */
  void (*found)(void);                                 /* the unit is known now. Before anything else */
  u32 (*fps)(void);                                    /* how many pictures a second the iPhone is asked for; after a change: carplay_rate() */
  void (*round)(int looked);                           /* now and then; looked: at least five times in a second */
  void (*anew)(void);                                  /* CarPlay is asked for from the beginning, by the user or a new iPhone */
  void (*place)(int x, int y, int w, int h);           /* w 0: nowhere */
  int (*opening)(void);                                /* no picture is overdue yet */
  int (*covered)(void);                                /* the display is somebody else's now, though the menu may say nothing of it */
  int (*wants_key)(void);
  int (*alone)(void);                                  /* the unit's own player has been ended */
} picture_way;
extern const picture_way plane_way;                    /* plane.c and graph30.c: an IHU 3.0. That of a 3.2 is in carplay.c */
void copy_large(u8 *to, const u8 *from, u32 n);        /* memory that is not cached, a multiple of 4 */
void video_drawn(void);                                /* the picture that video_take gave has been drawn: for the log */
u32 video_waited(void);                                /* how long ago, in ms, that picture came out of the decoder and was copied */
/* The decoder's pictures go into memory of the drawing thread's from now on (shared.c), four of them with `rows` rows of `row` bytes, and the colours
 * behind those; 0: into this file's own again. What video_take gave before stays valid, but its next picture may be a moment away. */
void video_share(u8 *const *to, int row, int rows);
int video_writes(void);                                /* one is just being written */
/* the newest picture: planes of w x h bytes and w/2 x h/2 pairs; 0: none. Drawing thread only; it stays valid until the next call. */
const u8 *video_take(const u8 **uv, int *w, int *h, int *fresh, int *which);      /* which: of video_share's four; -1: none of them */

/* Without even that copy: the graphics read the decoder's own buffers. It is asked for three more of them (video_more, from the next stream on). The
 * drawing thread makes textures of them; tries one out that is kept for it (LEND_ONE, video_held) while pictures go the other way still; and then
 * has video_take give them as `which` from SHARES on (LEND_ALL). number: which decoder is meant; another one has other buffers. */
enum { LEND_NONE, LEND_ONE, LEND_ALL, MOST_LENT = 32 };
extern int video_more;
extern int video_sorted;                               /* 1: the decoder may keep pictures back to sort them, as it does by itself */
int video_buffers(u8 **data, int *rows, u32 *number);  /* how many there are, 0: they cannot be had */
void video_lend(int how, u32 number);                  /* the one that was held goes back */
int video_held(void);                                  /* its number, -1: none yet */

/* ---- shared.c ---- */
enum { SHARES = 4, SHARE_ROW = 768, SHARE_ROWS = 896, SHARE_ALL = SHARE_ROWS * 3 / 2 };      /* the largest picture is 748 x 856; the colours come behind it */
enum { SHARE_NO, SHARE_NEW, SHARE_GOOD };
enum { TRY_SHARED, TRY_DIRECT };                       /* what is new, and may end a start badly: noted in data */
int try_may(int what);                                 /* once for each start. SHARE_...: what earlier starts have found */
void try_mark(int what, int on);                       /* it begins, or it is over */
void try_found(int what, int well);                    /* what came of it: for the next start */
int shared_begin(void);                                /* on the drawing thread. 1: there is an image of each of the four, not tried out yet */
void *shared_image(int which);
u8 *shared_memory(int which);
void shared_end(void);                                 /* nothing may be drawn from them any more */
void *image_make(u32 at, int rows);                    /* of memory with rows of SHARE_ROW bytes */
void image_end(void *image);
/* screen.c */
void screen_end(void);
void screen_buffers_gone(void);                        /* on the decoder's thread: returns once nothing is drawn from its buffers any more */
