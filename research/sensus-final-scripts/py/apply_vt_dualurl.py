# -*- coding: utf-8 -*-
"""VT/V61 feature 3: guidance<->cruise dual-URL scene switching (luka-style, but driven by carplay_route).

Root URL (itemType 3, anyContent) draws turn/ETA cards but AMap shows nothing without a route;
/map (itemType 1, map only) is what can keep a map during cruise. inside.c picks the scene from
carplay_route (mirrored into the injected struct by map.c) on the first frame and on every change.
Whether AMap actually pushes a /map stream during cruise is an on-car question; the switching logic
itself is verified in the ARM emulator."""
import pathlib, sys

repo = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\carplay_core_vt_repo")

# ---- inside.h: append fields at the very end (existing offsets untouched) ----
h = repo / "core" / "inside.h"
t = h.read_text(encoding="utf-8")
old = """  volatile u32 start;                                  /* what it was when this stream came */
} inside;"""
new = """  volatile u32 start;                                  /* what it was when this stream came */
  char url_map[96];                                    /* VT: map-only scene (/map) so cruise can keep a map without a route */
  volatile u32 route, route_was;                       /* VT: map.c mirrors carplay_route; the scene is switched whenever it changes */
} inside;"""
assert old in t
h.write_text(t.replace(old, new), encoding="utf-8")

# ---- inside.c ----
c = repo / "core" / "inside.c"
t = c.read_text(encoding="utf-8")

# (a) more(): switch the scene as soon as the route state changes
old = """    if (p->prime_step == 1) {
      u32 now_ms = FN(u32 (*)(void), p->does[DO_TICKS])();
      if (now_ms - p->prime_at >= 400u) { p->prime_step = 2; show(p, p->url); }
    }"""
new = """    if (p->prime_step == 1) {
      u32 now_ms = FN(u32 (*)(void), p->does[DO_TICKS])();
      if (now_ms - p->prime_at >= 400u) { p->prime_step = 2; show(p, p->url); }
    }
    if (p->on && p->url_map[0] && p->route != p->route_was) {   /* VT: guidance <-> cruise */
      p->route_was = p->route;
      show(p, p->route == 1 ? p->url : p->url_map);            /* guidance: map+cards; otherwise map-only so cruise still draws */
    }"""
assert old in t
t = t.replace(old, new)

# (b) first frame: pick the scene for the CURRENT route, and only prime the card layout for guidance
old = """    if (kind == OP_PICTURE && !shown++) {
      if (p->url_prime[0]) {
        show(p, p->url_prime);
        p->prime_at = FN(u32 (*)(void), p->does[DO_TICKS])();
        p->prime_step = 1;
      } else show(p, p->url);
    }"""
new = """    if (kind == OP_PICTURE && !shown++) {
      p->route_was = p->route;
      if (p->route == 1 && p->url_prime[0]) {                  /* VT: only guidance needs the card-layout prime */
        show(p, p->url_prime);
        p->prime_at = FN(u32 (*)(void), p->does[DO_TICKS])();
        p->prime_step = 1;
      } else show(p, p->route == 1 || !p->url_map[0] ? p->url : p->url_map);
    }"""
assert old in t
t = t.replace(old, new)
c.write_text(t, encoding="utf-8")

# ---- map.c ----
m = repo / "core" / "map.c"
t = m.read_text(encoding="utf-8")

old = '_Static_assert(sizeof(URL_PRIME) <= sizeof(((inside *)0)->url_prime), "URL_PRIME must fit inside.url_prime without truncation");'
new = ('static const char URL_MAP[] = "maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no";\n'
       '_Static_assert(sizeof(URL_PRIME) <= sizeof(((inside *)0)->url_prime), "URL_PRIME must fit inside.url_prime without truncation");\n'
       '_Static_assert(sizeof(URL_MAP) <= sizeof(((inside *)0)->url_map), "URL_MAP must fit inside.url_map without truncation");')
assert old in t
t = t.replace(old, new)

old = '    fmt(p->url_prime, sizeof p->url_prime, "%s", URL_PRIME);   /* VQ: VK Right->Center prime restored, cluster gets navigation at plug-in */'
new = ('    fmt(p->url_prime, sizeof p->url_prime, "%s", URL_PRIME);   /* VQ: VK Right->Center prime restored, cluster gets navigation at plug-in */\n'
       '    fmt(p->url_map, sizeof p->url_map, "%s", URL_MAP);           /* VT: map-only scene for cruise */')
assert old in t
t = t.replace(old, new)

old = "    int ok = dipo_poke(AT(width), &p->width, bytes) && dipo_poke(AT(key_url), p->key_url, text_bytes) && dipo_poke(AT(ring), &ring, 4) && dipo_poke(AT(room), &at, 4);      /* room is last: with it, all is there */"
new = ("    u32 route_init[2] = { (u32)carplay_route, (u32)carplay_route };   /* VT: route + route_was start equal, so the first frame is not treated as a change */\n"
       "    int ok = dipo_poke(AT(width), &p->width, bytes) && dipo_poke(AT(key_url), p->key_url, text_bytes) && dipo_poke(AT(url_map), p->url_map, sizeof p->url_map) && dipo_poke(AT(route), route_init, 8) && dipo_poke(AT(ring), &ring, 4) && dipo_poke(AT(room), &at, 4);      /* room is last: with it, all is there */")
assert old in t
t = t.replace(old, new)

# map_beat: mirror carplay_route into the injected struct every 100 ms
old = """  if (now - looked >= 100) {
    looked = now;
    if (!dipo_peek(AT(infos), &is, sizeof is)) return;"""
new = """  if (there) {                                         /* VT: keep the injected route state fresh for the scene switch */
    static u32 route_sent = ~0u;
    u32 r = (u32)carplay_route;
    if (r != route_sent) { route_sent = r; dipo_poke(AT(route), &r, 4); }
  }
  if (now - looked >= 100) {
    looked = now;
    if (!dipo_peek(AT(infos), &is, sizeof is)) return;"""
assert old in t
t = t.replace(old, new)
m.write_text(t, encoding="utf-8")

print("APPLY_VT_DUALURL_OK")
