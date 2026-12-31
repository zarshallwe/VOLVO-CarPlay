/* graph30.h - the phone's picture on an IHU 3.0, on the unit's own video plane: see graph30.c */
#pragma once
#ifdef __cplusplus
extern "C" {
#endif

enum { G30_NONE, G30_OPENING, G30_READY, G30_PICTURE, G30_FAILED, G30_HUNG };     /* READY: joined, nothing started, the display untouched */

/* The stream is w x h; of each row the columns from `from`, `wide` of them, are shown, as large as fits a place of pw x ph.
 * 1: the filters are joined, 0: they are not, see graph30_error, -1: the car itself has a picture up. Waits for it, ten seconds at most. */
int graph30_open(int w, int h, int from, int wide, int pw, int ph);
void graph30_expect(int w, int h);                      /* a stream of this size comes, and goes into the queue from now on; the filters may be opened later, or still be in use for the last one. w 0: none comes */
void graph30_give(const unsigned char *p, unsigned n);  /* the stream's settings, or a picture, with start codes. Copies; never waits for the filters */
void graph30_times(unsigned came, unsigned due);        /* right before graph30_give, by the same thread: when that picture came, and when it is to be seen (the same: not known) */
int graph30_close(void);                               /* the picture away, the display as it was, the filters let go. 0: one of them hangs */
int graph30_held(void);                                /* 1: some program has the unit's decoder open, or has left its events behind */
int graph30_state(void);
const char *graph30_error(void);                       /* "": none */
unsigned graph30_shown(void);                          /* pictures the renderer has taken */
extern volatile int graph30_own_drawing;               /* 0: the decoder draws each picture itself, and waits for the renderer. For the next graph30_open */
int graph30_apart(void);                               /* 1: since the last graph30_open a picture has been given to the thread that only draws. Before that nothing can be its fault */
int graph30_in_turn(void);                             /* 1: a picture is up, and the decoder has to wait for the renderer each time */
int graph30_alone(void);                               /* 1: the unit's own player has been ended for this picture: nobody else takes anything from the phone's stream */
int graph30_waiting(void);                             /* how many whole pictures wait for the decoder */
int graph30_room(void);                                /* frames the graph queue can still accept. All of it from the start on, before anything is expected: carplay.c reads nothing without */
int graph30_wants_key(void);                           /* 1, now and then: it could show, and waits for a whole picture */
int graph30_idle(void);                                /* 1: the filters have run, and nothing is asked of them now */

/* Where on the screen the picture may be; w 0: nowhere, and the graph's own thread takes it away at once. Any thread.
 * It comes up by itself when a whole picture is there, and steps aside for anything else that takes the display. */
void graph30_place(int x, int y, int w, int h);
void graph30_tidy(void);                               /* now and then: hides what had to be left up while the camera had the display. Not Qt's thread */
void graph30_anew(void);                               /* CarPlay is asked for from the beginning: the mode that the display has now is the car's own */
int graph30_covered(void);                             /* 1: something else has taken the display from the picture, the camera for one. Until graph30_tidy sees it given back */
int graph30_rows(void);                                /* how many rows of the place the picture fills, from its top; 0: none is open */
void graph30_check(void);                              /* at the start: a run that died with its picture up left the display in its mode */
int graph30_end(void);                                 /* the program ends; 0: a filter did not close */

#ifdef __cplusplus
}
#endif
