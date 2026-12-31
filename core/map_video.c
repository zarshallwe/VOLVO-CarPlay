/* map_video.c - video.c once more, under other names: the decoder for the map, beside that for the middle screen. From Lysview 2.0 */
#define video_failed map_failed
#define video_pictures map_pictures
#define video_start map_start
#define video_push map_push
#define video_room map_room
#define video_stop map_stop
#define video_closed map_closed
#define video_came map_came
#define video_drawn map_drawn
#define video_waited map_waited
#define video_look map_look
#define video_take map_take
#include "internal.h"
#define SECOND
#include "video.c"
