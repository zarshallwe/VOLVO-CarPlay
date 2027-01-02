/* carplay_core.h - all that an app needs to show CarPlay by itself on a Volvo Sensus head unit (IHU 3.2, or 3.0).
 *
 * The unit's own programs go on doing the talking with the iPhone. This makes them ask it for a larger picture at up to 60 a second, reads the
 * H.264 stream along with them, decodes it, draws it into your window and passes touches on. docs/how-it-works.md says how.
 *
 * In the order in which example/ uses it:
 *
 *   core_start(&app);                    the log. First of all, as everything else writes into it
 *   carplay_start();                     as early as you can, before Qt: the iPhone may connect meanwhile
 *   screen_start();                      then connect screen_draw to QQuickWindow::afterRendering, as a direct connection
 *                                        and screen_swapped to QQuickWindow::frameSwapped
 *   video_came = f;                      f: have the window drawn again
 *   carplay_show(1);                     you want CarPlay on the screen
 *   carplay_place(PLACE_FULL, ...);      each time that your app's place on the screen, or carplay_live, has changed
 *   carplay_press();                     from your MouseArea's onPressed
 *   carplay_end();                       when your app ends: the unit gets its own size back
 *
 * Everything is C and may be called from the window's thread; none of it waits, except carplay_end (5 seconds at most; on a 3.0 it can take longer, as
 * the unit's display has to be put back, and up to two minutes if the app is closed just when the iPhone is to connect once more) and log_sync. */
#pragma once
#include <ihu/ihu.h>
#ifdef __cplusplus
extern "C" {
#endif

/* ---- start ---- */
typedef struct {
  const wchar_t *data;                                 /* a folder that your app may write to, with a \ at its end. It has to be there already */
  const wchar_t *stick_logs;                           /* the logs are copied to a USB stick that has a folder of this name; 0: never */
  const wchar_t *shared_logs;                          /* the log also goes to \HDD3\homebrew\logs\<this name>\view.log, which other apps can read. Letters and digits; 0: never */
} core_app;
void core_start(const core_app *app);                  /* app has to stay where it is */

/* ---- how things stand. Read them whenever you like; nothing calls you when they change ---- */
enum {
  LINK_RIVAL = -3,                                     /* another app shows CarPlay in this way already. Goes on by itself when that has ended */
  LINK_OTHER,                                          /* this unit has another DiPO.exe than the one this was made for. Nothing was changed */
  LINK_CLOSED,                                         /* DiPO.exe cannot be read or written */
  LINK_NONE, LINK_READY, LINK_PHONE                    /* not found yet; there; there, with an iPhone */
};
extern volatile int carplay_link;
/* Window eligibility sampled by the worker. LINK_PHONE also includes session 3 (connecting). */
enum { ENTRY_WAIT, ENTRY_DETACHED, ENTRY_BUSY, ENTRY_READY };
extern volatile int carplay_entry;
extern volatile unsigned carplay_sum;                  /* the checksum of the unit's DiPO.exe once it has been read, also of one that is not known: show it with LINK_OTHER, as it is what has to be reported */
extern volatile int carplay_size;                      /* the iPhone's picture. 0: the unit's own size; 1: large from the next connection on; 2: large; 3: the unit's own from the next connection on */
enum { LIVE_NOT_BACK = -5, LIVE_NO_DECODER, LIVE_NO_PICTURE, LIVE_NO_ANSWER, LIVE_NO_RING, LIVE_NO, LIVE_ASKED, LIVE_YES, LIVE_REJOIN };
extern volatile int carplay_lent;                      /* 1: the camera, a call or a dark screen has the screen; 2: for three seconds after that. The unit may bring the app back on the home screen */
extern volatile int carplay_live;                      /* LIVE_YES: there is a picture. Below 0: why it ended; carplay_show(1) tries once more.
                                                        * LIVE_REJOIN: the iPhone connects once more, see carplay_rejoin; LIVE_NOT_BACK: it did not come back, and has to be unplugged and connected */
extern volatile int carplay_x, carplay_y, carplay_w, carplay_h;      /* the picture, and where it is in full view. carplay_w 0: there is none */
/* 1: an IHU 3.0. The picture is on the unit's video plane, UNDER your window, and only in full view: your page has to be see-through where the picture
 * is while carplay_live is LIVE_YES (example/qml/main.qml), and there is nothing for screen_draw to draw. video_came is not called, and there is no
 * tile, no screen_hole and no map on the driver display. */
extern volatile int carplay_plane;

/* ---- CarPlay ---- */
void carplay_start(void);
void carplay_under(void);                              /* once: your page is made for a picture that lies under it, see carplay_plane. Without it an IHU 3.0 is LINK_OTHER, and nothing is changed there */
void carplay_resize(void);                             /* the large size from the next connection on. carplay_start does it too, unless the last start ended badly */
/* 1: an iPhone that was connected before your app was opened, and so has the unit's own size, is made to connect once more without being unplugged. It takes about
 * 10 seconds; not during a call. Off until you ask for it. Only for an IHU 3.0: nothing happens on another. It has the car's CarPlay program end and begin the
 * iPhone's session. If that goes wrong, carplay_live is LIVE_NOT_BACK. */
void carplay_rejoin(int on);
void carplay_show(int on);                             /* 1: shown whenever your app is on the screen, until 0 or until it fails */
void carplay_end(void);

/* ---- the picture ---- */
enum { FULL_X = 10, FULL_Y = 56, FULL_W = 748, FULL_H = 856 };       /* the place that an app gets in full view, and the size that the iPhone is asked for */
enum { PLACE_NONE, PLACE_TILE, PLACE_FULL };           /* not on the screen, opened on the home screen, full view */

/* Where the picture goes, in pixels of the screen; gives 1 if there is one now.
 * PLACE_FULL: the whole picture, in the middle of the full view, whatever x, y, w and h are.
 * PLACE_TILE: as wide as w, and as much of its lower part as fits into h, because the iPhone cannot be asked for another shape before it connects
 * anew. No touches are passed on there: the unit turns the pages of its home screen with the same swipes (docs/how-it-works.md). */
int carplay_place(int place, int x, int y, int w, int h);
int screen_start(void);                                /* 0: OpenGL ES cannot be had */
void screen_draw(void);                                /* on the drawing thread, with Qt's context: draws over what Qt has drawn, and leaves its settings alone */
void screen_swapped(void);                             /* from QQuickWindow::frameSwapped: what was drawn is on the screen. For the times in the log, and to find the faster way */
void screen_hole(int x, int y, int r);                 /* a round place left out of the picture, for a button of yours; r 0: none */
extern void (*volatile video_came)(void);              /* called for each decoded picture, on the decoder's thread: only pass a signal on */
extern volatile unsigned video_pictures, screen_drawn; /* how many have been decoded, and drawn */

/* ---- two fingers on the picture in full view: zoom, where the iPhone's app has that (Apple Maps from iOS 26 on), and a slide to the side, which is not for
 * the iPhone: carplay_slides counts it, and your page leaves full view. Off until you ask for it; from the iPhone's next connection on. NOT TRIED IN A CAR
 * YET: if CarPlay takes no touches with it, turn it off and connect the iPhone again. ---- */
enum {
  PINCH_ONE = -2,                                      /* this iPhone could not be told of two fingers: it has one, as ever */
  PINCH_OTHER,                                         /* this unit's DipoClient.dll is not known. Nothing was changed */
  PINCH_OFF, PINCH_WAITS,                              /* WAITS: for the iPhone to connect */
  PINCH_REPLUG,                                        /* it had connected before: it has to be unplugged and connected again */
  PINCH_TWO                                            /* this iPhone knows of two */
};
extern volatile int pinch_state, carplay_slides;
void carplay_fingers(int fingers);                     /* 2 or 1. Remembered for the next starts */
void carplay_slide_by_car(int yes);                    /* 1: a slide also does what the car's own icon in CarPlay does. For a page that has no way out of full view */

/* ---- the iPhone's own map on the driver display (DIM), whatever is open on the middle screen. Off until you ask for it. EXPERIMENTAL: it may
 * stutter, freeze or stop CarPlay, and the unit may restart. It is there from the iPhone's next connection on, in the place of the car's own map,
 * which the driver has to have on show there. The middle screen comes first: when it falls behind, the map is turned off by itself. ---- */
enum {
  DIM_TOO_SLOW = -5,                                   /* the middle screen fell behind: off until the iPhone's next connection */
  DIM_NO_DECODER,
  DIM_OTHER,                                           /* this unit has another DiPO.exe or DipoClient.dll than those it was made for. Nothing was changed */
  DIM_CLOSED,                                          /* DiPO.exe cannot be written */
  DIM_GIVEN_UP,                                        /* the iPhone did not connect with it, or the unit went down with it */
  DIM_OFF, DIM_WAITS,                                  /* WAITS: for an iPhone */
  DIM_REPLUG,                                          /* the iPhone was connected before: unplug it and connect it again */
  DIM_ASKED, DIM_NONE,                                 /* NONE: this iPhone sends no map */
  DIM_LIVE
};
extern volatile int dim_state, dim_rate, dim_chip;
extern volatile int carplay_route;                     /* who guides a route: 0 nobody, 1 the iPhone, 2 the car's own navigation. Only one can: the one that starts ends the other's */
void dim_map(int rate);                                /* pictures a second, 30 or 60; 0: off. Remembered for the next starts */
void dim_way(int chip);                                /* what decodes it. 0: the processor, so that the video chip is the middle screen's alone; 1: the video chip. Remembered too */

/* ---- touches ---- */
void carplay_press(void);                              /* a finger has come down on the picture in full view; where, the core finds out itself */

/* ---- the log: <data>out\view-NNNN.log, of the last three runs. %d %u %x %s %c, and %S for 16-bit text ---- */
enum { LOG_ERROR, LOG_INFO, LOG_DETAIL };
void log_line(int level, const char *f, ...);          /* from any thread, never waits for the disk. Nothing private belongs into it */
void log_sync(void);                                   /* waits until all of it is on the disk, a second at most: before a step that may end badly */
#define LOGE(...) log_line(LOG_ERROR, __VA_ARGS__)
#define LOG(...) log_line(LOG_INFO, __VA_ARGS__)
#define LOGD(...) log_line(LOG_DETAIL, __VA_ARGS__)
#ifdef __cplusplus
}
#endif
