/* map.c - the iPhone's own map for the driver display (DIM): has inside.c put into the unit's DiPO.exe (into.c), takes from there what the iPhone sends for a
 * second screen, and gives it to a decoder of its own (map_video.c). display.c draws what comes out. See inside.c for how the iPhone is asked.
 * From Lysview 2.0 by Zephyre195. Changed for this core: 60 pictures a second can be asked for, the middle screen keeps its own 60, and the map is
 * turned off when the middle screen falls behind beside it (dim_watch).
 *
 * Everything runs on carplay.c's thread and is in memory only: when the unit restarts, it is as it was. The code stays in DiPO.exe when
 * the app ends, as the iPhone is connected with it; the next start finds it there. If the iPhone cannot connect with it three times, or the unit went
 * down twice right after it had connected, it is turned off by itself. Nothing of this runs before dim_map() is called. */
#include "internal.h"
#include "h264.h"
#include "inside.h"

volatile int dim_state, dim_rate;                      /* DIM_..., and what was chosen last */
static volatile int on, changed;                       /* from the page */
static int stream_now(void);
static int strikes, slow;                              /* see dim_watch */
enum { MAP_W = 640, MAP_H = 480 };                     /* VG: UQ/V32 proven 640x480 canvas (iPhone draws a 640x480 stream, 1:1 on the 640x480 plane) */
/* VG: UQ/V32 proven safeArea on this cluster (user-verified compact single-row turn card + ETA, centered between the two dials).
 * Width 304 px (x=168..472) keeps turn/ETA cards narrow and out from under the gauge arcs; height 414 px leaves room above and below.
 * Physical size 110x83 mm matches UQ/V32 (110/640 = 0.172 mm/dot) instead of CarPlay-Core's 115x69 mm, which gave a 640x384 canvas
 * that MapKit zoomed in too far (huge road labels and position arrow). */
enum { SAFE_X = 168, SAFE_Y = 8, SAFE_W = 304, SAFE_H = 414 };
/* topAligned: the turn card is above the map. Without it an iPhone puts the card in a column at the side while it navigates, and moves the
 * middle of the map away from that. showCompass=no matches UQ/V32; length incl. NUL = 82 bytes, safely inside inside.url[96]. */
static const char URL[] = "maps:/car/instrumentcluster?showCompass=no&showETA=yes&maneuverLayout=topAligned";
_Static_assert(sizeof(URL) <= sizeof(((inside *)0)->url), "URL must fit inside.url without truncation");

static u32 there;                                      /* where our memory is in DiPO.exe (into.c), once it is ready for the map */
static struct { u32 infos, sessions, setups, asked, came, ended, bad, port, error, sealed; } is, was;
#define AT(what) (there + (u32)__builtin_offsetof(inside, what))
typedef char counters_check[__builtin_offsetof(inside, sealed) - __builtin_offsetof(inside, infos) + 4 == sizeof is ? 1 : -1];

/* what the map needs of what into.c puts there. 1: it is ready; 0: not yet; below 0: DIM_... */
static int ready(u32 now)
{
  static u32 room_in;                                  /* the one that has room for the pictures already */
  int r = !dipo_ui ? INTO_OTHER : into_ready(now);     /* only a 3.2 of which this place is known has had it in a car */
  if (r == INTO_OTHER || (r > 0 && !into_has_map)) return DIM_OTHER;
  if (r <= 0) return r ? DIM_CLOSED : 0;
  there = into_at;
  if (room_in == there) return 1;
  u32 room = 0;
  if (!dipo_peek(AT(room), &room, 4)) return 0;
  if (!room) {                                         /* 1.5 MB, so not before it is wanted */
    inside *p = ihu_alloc(sizeof *p);
    u32 first = __builtin_offsetof(inside, width), bytes = __builtin_offsetof(inside, room) - first, texts = __builtin_offsetof(inside, key_url), text_bytes = __builtin_offsetof(inside, on) - texts;
    u32 at = into_room(INSIDE_ROOM + INSIDE_RING), ring = at + INSIDE_ROOM;
    if (!p || !at) { LOGE("[map] no memory in DiPO.exe, error %u", GetLastError()); if (p) ihu_free(p); return DIM_CLOSED; }
    p->width = MAP_W; p->height = MAP_H; p->wide_mm = 110; p->high_mm = 83; p->fps = (u32)dim_rate;      /* as many dots in a millimetre as on the middle screen */
    p->safe[0] = SAFE_X; p->safe[1] = SAFE_Y; p->safe[2] = SAFE_W; p->safe[3] = SAFE_H;
    fmt(p->key_url, sizeof p->key_url, "initialURL"); fmt(p->key_features, sizeof p->key_features, "enabledFeatures"); fmt(p->alt, sizeof p->alt, "altScreen");
    fmt(p->areas, sizeof p->areas, "viewAreas"); fmt(p->key_first, sizeof p->key_first, "initialViewArea"); fmt(p->key_safe, sizeof p->key_safe, "safeArea");
    fmt(p->key_x, sizeof p->key_x, "originXPixels"); fmt(p->key_y, sizeof p->key_y, "originYPixels"); fmt(p->show, sizeof p->show, "showUI");
    fmt(p->id, sizeof p->id, "b8000000-5056-4d41-8000-0000000000b8");
    int ok = dipo_poke(AT(width), &p->width, bytes) && dipo_poke(AT(key_url), p->key_url, text_bytes) && dipo_poke(AT(ring), &ring, 4) && dipo_poke(AT(room), &at, 4);      /* room is last: with it, all is there */
    ihu_free(p);
    if (!ok) return DIM_CLOSED;
    LOG("[map] %u KB for its pictures at %x", (INSIDE_ROOM + INSIDE_RING) >> 10, at);
  }
  room_in = there;
  return 1;
}

/* ---- the stream ---- */
static u8 *record;
static u32 at, frames;
static int need_key, running, over;                   /* need_key: only a whole picture helps; over: and none will come before the next connection */
static int wants_key, asks, asks_all, no_asking;       /* wants_key: one has to be asked for; asks: how often it was, without an answer; no_asking: that did harm */
static u32 asked_at, began_at, keys_then;
enum { MOST_ASKS = 3, MOST_ASKS_ALL = 10, ASK_EVERY = 2000 };
static h264_sps shape;

/* An iPhone sends one whole picture of the map by itself, the first, so no picture may be left out: they wait in the ring. If that one is gone, it is
 * asked for another (key_wanted in inside.c). Lysview 2.0 asked in a way that gave one of the middle screen instead, 965 times in a car, and CarPlay's
 * picture ended with that. So it is asked a few times only, and never again once it answers with the middle screen or CarPlay ends. */
static void broken(const char *why) { if (!wants_key && !over) LOG("[map] %s: a whole one is needed", why); need_key = wants_key = 1; }
static void asked_enough(const char *why)
{
  LOGE("[map] %s: no map before the iPhone's next connection", why);
  over = 1; wants_key = 0;
  map_asking(0);
}
static void ask_for_key(u32 now, int session)
{
  static const u32 yes = 1;
  static int live_was;
  int live = carplay_live, ended = live_was == LIVE_YES && live != LIVE_YES;
  live_was = live;
  if (!wants_key || !stream_now() || over || slow > 1) return;
  if (asks && ended) { no_asking = 1; asked_enough("CarPlay's picture ended after it was asked for"); return; }
  if (asks && now - asked_at >= ASK_EVERY - 500 && live == LIVE_YES && carplay_keys() != keys_then) { no_asking = 1; asked_enough("the iPhone sent a picture of the middle screen instead"); return; }
  if (asks && now - asked_at < ASK_EVERY) return;
  if (no_asking || asks >= MOST_ASKS || asks_all >= MOST_ASKS_ALL) { asked_enough(no_asking ? "asking did harm before" : "no whole picture came"); return; }
  if (session != 4 || live == LIVE_ASKED || now - began_at < 1000) return;      /* not while anything connects */
  keys_then = carplay_keys(); asked_at = now; asks++; asks_all++;
  map_asking(1);
  LOG("[map] the iPhone is asked for a whole picture, time %d", asks);
  if (!dipo_poke(AT(key_wanted), &yes, 4)) asked_enough("it cannot be asked");
}

static void settings(const u8 *a, u32 n, u32 now)      /* an "avcC" record: the stream's settings, each with its length in two bytes */
{
  static u8 o[INSIDE_SETTINGS + 64];
  u32 m = 0, k = 6;
  h264_sps s;
  char h[120];
  int good = 0;
  LOG("[map] settings, %u bytes: %s", n, hex_text(h, sizeof h, a, n, 38));
  if (n < 8 || n > INSIDE_SETTINGS || a[0] != 1) return;
  for (int set = 0; set < 2; set++) {
    for (int c = set ? k < n ? a[k++] : 0 : a[5] & 31; c > 0; c--) {
      u32 l = k + 2 <= n ? (u32)a[k] << 8 | a[k + 1] : ~0u;
      if (l > n - k - 2 || k + 2 > n || m + 4 + l > sizeof o) { LOGE("[map] settings that cannot be read"); return; }
      if (!set && !good) good = h264_read_sps(&s, a + k + 2, l);
      memset(o + m, 0, 3); o[m + 3] = 1; memcpy(o + m + 4, a + k + 2, l);
      m += 4 + l; k += 2 + l;
    }
  }
  if (!good || s.width < 16 || s.height < 16 || s.width > 1280 || s.height > 1024) { LOGE("[map] a stream that cannot be shown"); return; }
  if (!running || s.width != shape.width || s.height != shape.height) {
    shape = s; running = 1;
    LOG("[map] the iPhone sends %dx%d, profile %d, level %d", s.width, s.height, s.profile, s.level);
    map_start((s.width + 15) & ~15, (s.height + 15) & ~15, 0, 0, s.width, s.height);
  }
  need_key = 1;
  map_push(o, m, now, 1);
}

static void picture(u8 *p, u32 n, u32 now)
{
  h264_info i;
  if (!running) return;
  if (map_lost) { map_lost = 0; broken("a broken picture"); }
  h264_take(&i, p, n);
  if (!i.starts || i.bad) return;
  if (need_key && !(i.types & 1 << 5)) return;
  if (wants_key && asks) { LOG("[map] a whole picture came %u ms after it was asked for", now - asked_at); map_asking(0); }
  need_key = over = wants_key = asks = 0; frames++;
  map_push(p, n, now, 0);
}

static int from_ring(u32 from, u8 *to, u32 n)
{
  u32 k = from & (INSIDE_RING - 1), first = INSIDE_RING - k < n ? INSIDE_RING - k : n, ring = 0;
  return dipo_peek(AT(ring), &ring, 4) && ring && dipo_peek(ring + k, to, first) && (first == n || dipo_peek(ring, to + first, n - first));
}

static void begin(u32 now)                             /* a stream that runs already, or a new one */
{
  u32 n = 0, start = 0, put = 0;
  if (!record && !(record = ihu_alloc(INSIDE_ROOM + 8))) return;
  running = 0; frames = 0; need_key = over = wants_key = asks = asks_all = 0; began_at = now;
  if (!dipo_peek(AT(start), &start, 4) || !dipo_peek(AT(put), &put, 4)) return;
  at = start;
  if (put - start <= INSIDE_RING) return;              /* all of it is there still */
  at = put;
  if (dipo_peek(AT(settings_bytes), &n, 4) && n && n <= INSIDE_SETTINGS && dipo_peek(AT(settings), record, n)) settings(record, n, now);
  broken("its first picture is gone");
}

static void take(u32 now)
{
  u32 put, head[2];
  if (!record || !dipo_peek(AT(put), &put, 4)) return;
  while (at != put && !(running && map_room() < 2)) {
    u32 whole = 0;
    int ok = put - at <= INSIDE_RING && from_ring(at, (u8 *)head, 8) && head[0] <= INSIDE_ROOM && (whole = (head[0] + 3) & ~3u) + 8 <= put - at && from_ring(at + 8, record, whole);
    u32 then = put;
    if (!ok || !dipo_peek(AT(put), &then, 4) || then - at > INSIDE_RING) { at = then; broken("too late for a picture"); return; }
    at += 8 + whole;
    if (head[1] == 1) settings(record, head[0], now); else picture(record, head[0], now);
  }
}

static void stop(void) { if (running) map_stop(); running = 0; }

/* ---- */
static void give_up(int why) { LOGE("[map] turned off: %d", why); stop(); on = 0; dim_state = why; map_mark(0); }

static int stream, active, told, lost;                 /* the iPhone sends; `on` has reached DiPO.exe; the rate it was told, -1: none; it was unplugged while it sent */
static int stream_now(void) { return stream; }
static int tell(u32 want)                              /* what the next iPhone is to be told */
{
  u32 rate = (u32)dim_rate;
  char url[sizeof ((inside *)0)->url] = { 0 };
  fmt(url, sizeof url, "%s", URL);
  return dipo_poke(AT(url), url, sizeof url) && dipo_poke(AT(fps), &rate, 4) && dipo_poke(AT(on), &want, 4);
}

int map_gap(void) { return dim_rate > 30 ? 15 : 30; }  /* ms from one picture on the driver display to the next, at least: its chip takes over a new one 60 times a second */

/* The middle screen comes first. Step 1: the map is not drawn any more, and the car's own is there again. Step 2: it is not decoded any more
 * either, which is not to be undone before the iPhone connects anew. */
static void step_aside(const char *why)
{
  strikes = 0;
  if (!slow++) { LOGE("[map] the middle screen falls behind beside it (%s): not drawn any more", why); display_show(0); }
  else { LOGE("[map] and still does (%s): not decoded any more either", why); stop(); over = 1; }
}
/* at once: pictures of the middle screen wait for their decoder, which loses them, and with them the stream, when 24 do. Not in its first three
 * seconds, as they wait there until the decoder is open */
static void look_at_middle(u32 now)
{
  static u32 live_since, full_since;
  if (carplay_live != LIVE_YES) { live_since = full_since = 0; return; }
  if (!live_since) live_since = now | 1;
  if (!stream || slow > 1 || now - live_since < 3000 || video_room() >= 14) { full_since = 0; return; }
  if (!full_since) full_since = now | 1;
  if ((int)(now - full_since) >= (slow ? 300 : 100)) { full_since = 0; step_aside("its pictures wait"); }
}
/* and every five seconds, how it does on the whole: two bad times in a row are one too many */
void dim_watch(u32 came, u32 decoded, u32 drawn)
{
  int bad = (came >= 10 && decoded * 100 < came * 85) || (came >= 30 && drawn < 20);
  if (!on || !stream || slow > 1 || !bad) { strikes = 0; return; }
  LOG("[map] the middle screen does badly beside it: a second, %u came, %u decoded, %u drawn", came, decoded, drawn);
  if (++strikes == 2) step_aside("on the whole");
}

static void numbers(u32 now)                           /* every five seconds: what it does and what it takes */
{
  static u32 from, frames_then, pictures_then, drawn_then, ms_then, drawing_then;
  u32 t = now - from;
  if (from && t < 5000) return;
  if (from && t < 8000 && stream && frames > frames_then)
    LOG("[map] a second: %u came, %u ready, %u drawn; the processor was at it for %u ms, drawing took %u ms; %d places free", (frames - frames_then) * 1000 / t, (map_pictures - pictures_then) * 1000 / t,
        (display_drawn - drawn_then) * 1000 / t, (map_ms - ms_then) * 1000 / t, (display_ms - drawing_then) * 1000 / t, map_room());
  from = now | 1; frames_then = frames; pictures_then = map_pictures; drawn_then = display_drawn; ms_then = map_ms; drawing_then = display_ms;
}

void map_beat(u32 now, int session)                    /* session: 3, 4: an iPhone is connected with CarPlay */
{
  static u32 looked, taken, drawn_at, tries_at, held, since;
  static int tries, phone_was;
  if (changed) {
    changed = 0; tries = 0; slow = slow > 1 ? slow : 0; strikes = 0;
    if (there) tell((u32)on);
    if (!on) dim_state = DIM_OFF;
    else if (dim_state <= 0) dim_state = DIM_WAITS;
  }
  if (!on) {                                           /* what the iPhone sends already is decoded on, unseen: turned on again, it needs every picture */
    if (display_state == DISPLAY_MAP) display_show(0);
    if (!active || now - taken < 8) return;
    taken = now;
    if (!dipo_peek(AT(infos), &is, sizeof is) || is.came != was.came || is.came == is.ended) { stop(); active = stream = 0; return; }
    if (stream && slow < 2) take(now);
    return;
  }
  if (!there) {
    int r = ready(now);
    if (r < 0) { give_up(r); return; }
    if (!r) return;
    active = 0; told = dim_rate;
  }
  into_ready(now);
  if (!active) {
    if (!dipo_peek(AT(infos), &is, sizeof is) || !tell(1)) { map_gone(); return; }
    was = is; active = 1; since = now; lost = 0;
    stream = is.came != is.ended;                      /* turned on again, or the app was started anew, while it is sent */
    if (stream) begin(now); else told = -1;
  }
  int phone = session == 3 || session == 4;
  if (phone_was && !phone) {                           /* a pulled cable does not end the stream inside: it waits on */
    static const u32 no = 0;
    lost = 1;
    dipo_poke(AT(key_wanted), &no, 4);                 /* the session that it would be asked with is gone */
    map_asking(0);
  }
  phone_was = phone;
  if (now - looked >= 100) {
    looked = now;
    if (!dipo_peek(AT(infos), &is, sizeof is)) return;
    if (memcmp(&is, &was, sizeof is))
      LOG("[map] told %u times, connected %u, asked for streams %u, for the map %u; the stream has come %u, ended %u; port %u, kind of key %u, bad %u, error %x", is.infos, is.sessions, is.setups, is.asked, is.came, is.ended, is.port, is.sealed, is.bad, is.error);
    if (is.infos != was.infos) {
      told = dim_rate; since = now;
      map_trying(1);
      if (!phone && (!tries_at || now - tries_at > 5000)) { tries_at = now | 1; tries++; }
    }
    if (!phone) held = 0; else if (!held) held = now | 1; else if (now - held > 20000 && now - held < 21000) { tries = 0; map_trying(0); }
    if (tries > 3) { was = is; tell(0); active = 0; give_up(DIM_GIVEN_UP); return; }
    if (is.came != was.came) { stop(); begin(now); lost = 0; slow = strikes = 0; }
    stream = is.came != is.ended && !lost;
    if (!stream) stop();
    was = is;
    int live = stream && frames && !need_key && !map_failed && !slow;
    dim_state = stream && map_failed ? DIM_NO_DECODER : slow ? DIM_TOO_SLOW : !phone && !stream ? DIM_WAITS : told != dim_rate || (stream && over) ? DIM_REPLUG : live ? DIM_LIVE : (stream && wants_key) || now - since < 20000 ? DIM_ASKED : DIM_NONE;
    if (live && display_state <= 0 && (display_state != DISPLAY_NONE || !drawn_at || now - drawn_at > 10000)) { drawn_at = now | 1; display_show(1); }
    if (!live && display_state == DISPLAY_MAP) display_show(0);
    numbers(now);
  }
  look_at_middle(now);
  if (stream && slow < 2 && now - taken >= 8) { taken = now; take(now); }
  ask_for_key(now, session);
}

void map_gone(void) { stop(); stream = active = 0; there = 0; if (on) dim_state = DIM_WAITS; }      /* DiPO.exe has ended, and with it all that was in it */
void dim_map(int rate)
{
  if (rate) dim_rate = rate > 30 ? 60 : 30;
  on = rate != 0; map_mark(rate ? dim_rate : 0); changed = 1;
  no_asking = 0; keep_mark(L"key-bad", 0);             /* chosen anew: it may be tried again */
}
void dim_way(int chip) { dim_chip = chip != 0; keep_mark(L"map-chip", dim_chip); }      /* from the next connection on: another decoder would need a whole picture */
void map_was_on(int rate) { no_asking = has_mark(L"key-bad"); dim_rate = rate; dim_state = DIM_WAITS; on = 1; changed = 1; }
