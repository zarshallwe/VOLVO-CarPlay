/* unit.h - what the files of Lysview share. Everything here is C; the window is C++ (shell.cpp). */
#pragma once
#include <ihu/ihu.h>
#include "util.h"
#ifdef __cplusplus
extern "C" {
#endif

/* ---- log.c ---- */
enum { LOG_ERROR, LOG_INFO, LOG_DETAIL };
void log_start(void);                                  /* data\out\view-NNNN.log */
void log_run(void);                                    /* the thread that writes it */
void log_sync(void);                                   /* waits until everything is on the disk: before a step that may end badly */
void log_line(int level, const char *f, ...);          /* from any thread, never waits for the disk */
#define LOGE(...) log_line(LOG_ERROR, __VA_ARGS__)
#define LOG(...) log_line(LOG_INFO, __VA_ARGS__)
#define LOGD(...) log_line(LOG_DETAIL, __VA_ARGS__)
extern const wchar_t *g_data;                          /* "...\0x000000B9\data\" */
extern wchar_t g_out[300];                             /* "...\0x000000B9\data\out" */
extern wchar_t g_base[260];                            /* "...\0x000000B9\" */

typedef struct { int cs[8]; } lock;                    /* CRITICAL_SECTION */
#define lock_init(l) InitializeCriticalSection(l)
#define lock_in(l) EnterCriticalSection(l)
#define lock_out(l) LeaveCriticalSection(l)
HANDLE thread_start(const char *name, DWORD (*fn)(void *), void *arg, DWORD stack, int priority);     /* 251: normal; smaller is more urgent */
void *dll_function(HANDLE dll, const char *name);      /* with a line in the log if it is not there */
HANDLE dll_load(const char *name);
extern void *(*copy_fast)(void *, const void *, size_t);    /* the unit's own memcpy */
void touch_stack(int pages);                           /* before a function with large frames runs on a thread */

/* ---- carplay.c ---- */
enum { FULL_X = 10, FULL_Y = 56, FULL_W = 748, FULL_H = 856 };       /* the place an app gets in full view */
enum { LINK_OTHER = -2, LINK_CLOSED, LINK_NONE, LINK_READY, LINK_PHONE };
enum { LIVE_NO_DECODER = -4, LIVE_NO_PICTURE, LIVE_NO_ANSWER, LIVE_NO_RING, LIVE_NO, LIVE_ASKED, LIVE_YES };
extern volatile int carplay_link;                      /* the unit's CarPlay program: not the one we know, cannot be reached, not found yet, there, there with an iPhone */
extern volatile int carplay_size;                      /* 0: the unit's own; 1: ours from the next connection on; 2: ours; 3: the unit's own from the next connection on */
extern volatile int carplay_live;                      /* below 0: why it ended */
extern volatile int carplay_x, carplay_y, carplay_w, carplay_h;      /* where the picture is. carplay_w 0: there is none */
void carplay_start(void);
void carplay_resize(void);                             /* the full size, for the next iPhone that connects; carplay_start does it too */
void plane_user_pause(int on);
void carplay_show(int on);                             /* it is shown whenever the app is in full view, until 0 or until it fails */
void carplay_full(int on);                             /* whether the app is in full view */
void carplay_press(void);                              /* a finger has come down on the picture */
void carplay_end(void);                                /* before the program ends: the unit's own size again */
int  carplay_interrupt_active(void);                   /* 1 while DiPO menu reports reverse camera or phone call on screen */
int  carplay_status_word(int which);                    /* read-only DiPO words for panel: 0 status, 1 owner, 2 stream, 3 session, 4 taken */
int  carplay_touch_mapped(void);                        /* 1 while touch box is mapped onto our fullscreen CarPlay picture */
int  carplay_take_native_cancel(void);                  /* one-shot: native DiPO owner took the screen back; pause until explicit entry */

void set_start_codes(u8 *p, u32 n);                    /* in place of each unit's length */

/* ---- dimplane.c: CarPlay map/guidance picture on the 12.3-inch driver display (ported from AA+) ---- */
void plane_check(void);                                /* at start: honour dim-map.off and the previous crash marker */
void plane_repair(void);                               /* put the car's own plane addresses back after a crash */
void plane_stop(void);
void plane_crash(void);                                /* from the crash handler */
int  plane_draw(const u8 *y, const u8 *uv, int w, int h);     /* NV12 frame -> 640 x 480 DIM plane; 1: shown */
void plane_close(void);                                /* give the DIM plane back to the car */
void plane_forget(void);                               /* after a clean close, allow the next map frame to open the plane again */
int  plane_held(void);
void plane_dare(void);
int  plane_big_on(void);                                /* 1 when data\dim-big.cfg enables the big-screen 3-state mode */
int  plane_big_mode(void);                              /* DIMBIG_CRUISE (0) / DIMBIG_NAV (1) / DIMBIG_MEDIA (2) */
int  dim_current_view(void);                            /* read-only DIM background view: 2 = Map, -1 unknown (AppSettingLib) */
void plane_big_beat(void);                              /* advance 3-state policy; from Qt timer every 200 ms */
int  plane_read_reg(u32 number, u32 *value);            /* read-only DTD1: register read on the shared handle */
int  plane_is_drawing(void);                             /* 1 when we currently own plane 2 for big map drawing */
int  plane_big_preset(void);                             /* current crop preset 0/1/2 (or -1 custom), read from active config */
int  dimbig_apply_preset(int preset);                    /* queues preset 0/1/2 for the DIM worker thread, updates label at once */
void plane_big_worker_start(void);                        /* starts the single owner thread of plane 2 (30 fps DIM map, off Qt thread) */
int  plane_dim_fps(void);                                 /* measured plane-2 push rate over the last second */
void plane_big_worker_join(unsigned ms);                 /* waits for the DIM worker to exit after plane_stop() */
int  plane_crop_params(int which);                        /* read-only crop values for panel: 0 cruise_y0, 1 nav_y0, 2 crop_h */
int  dim_try_set_map_view(void);                         /* guarded, verified attempt to set driver display background to Map (view=2); 1 = already Map, 0 = called, <0 error */
void carplay_diag_text(char *out, int cap);                 /* one-line read-only DiPO/iPhone diagnosis in UTF-8 */
/* ---- video.c ---- */
extern volatile int video_failed;                      /* 1: the decoder cannot be had */
extern volatile unsigned video_pictures;               /* how many have been decoded */
void video_start(int width, int height, int crop_x, int crop_y, int crop_w, int crop_h);     /* a new stream */
void video_push(const u8 *p, u32 n, u32 ts, int config);
int video_room(void);                                  /* how many more video_push takes now */
void video_stop(void);
/* the newest picture: planes of w x h bytes and w/2 x h/2 pairs; 0: none. Drawing thread only; it stays valid until the next call. */
const u8 *video_take(const u8 **uv, int *w, int *h, int *fresh);
int video_copy_latest(u8 *dst_y, u8 *dst_uv, int *w_out, int *h_out, int max_w, int max_h);

/* ---- video_second.c: independent 111 decoder instance (shares OpenMAX init refcount via video.c) ---- */
extern volatile int vid2_video_failed;
extern volatile unsigned vid2_video_pictures;
void vid2_video_start(int width, int height, int crop_x, int crop_y, int crop_w, int crop_h);
void vid2_video_push(const u8 *p, u32 n, u32 ts, int config);
int vid2_video_room(void);
void vid2_video_stop(void);
const u8 *vid2_video_take(const u8 **uv, int *w, int *h, int *fresh);
int vid2_video_copy_latest(u8 *dst_y, u8 *dst_uv, int *w_out, int *h_out, int max_w, int max_h);

/* ---- ui111.c: independent CarPlay type=111 instrument stream host ---- */
void ui111_start(void);
void ui111_stop(void);
int ui111_dimplane_mode(void);                /* 0 = legacy plane-2 path, 1 = draw 111, 2 = yield native plane 2 */
int ui111_user_enabled(void);
void ui111_set_user_enabled(int on);
void ui111_panel_text(int line, wchar_t *out, int cap);
int plane_user_paused(void);                  /* userPausedDim read from dimplane.c */

/* ---- components.c: UG one-shot read-only CarPlay binary extraction, user initiated ---- */
void component_copy_start(void);
int component_copy_running(void);
const wchar_t *component_copy_status(void);

/* ---- screen.c ---- */
int screen_start(void);
void screen_place(int x, int y, int w, int h);                 /* CarPlay picture rectangle */
void screen_draw(void);
extern volatile unsigned screen_drawn;

#ifdef __cplusplus
}
#endif
