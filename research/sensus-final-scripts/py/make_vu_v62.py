# -*- coding: utf-8 -*-
"""VU/V62 stability repair: remove VT/V61's real-car-falsified /map scene switching.

Keeps the VT steering-key self-healing and the user-selected 65% uniform scale.
Restores VQ/V58's first-frame root URL + one-time rightAligned prime and never
emits another showUI merely because carplay_route changes.
"""
import pathlib, shutil, sys

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
src_repo = R / "carplay_core_vt_repo"
dst_repo = R / "carplay_core_vu_repo"
src_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VT_App")
dst_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VU_App")
if dst_repo.exists() or dst_app.exists():
    sys.exit("VU tree already exists; refusing to overwrite an unknown state")
shutil.copytree(src_repo, dst_repo)
shutil.copytree(src_app, dst_app, ignore=shutil.ignore_patterns("build"))

def replace_once(path, old, new):
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    assert count == 1, (str(path), count, old[:100])
    path.write_text(text.replace(old, new, 1), encoding="utf-8")

inside = dst_repo / "core" / "inside.c"
replace_once(inside, """    if (p->on && p->url_map[0] && p->route != p->route_was) {   /* VT: guidance <-> cruise */
      p->route_was = p->route;
      show(p, p->route == 1 ? p->url : p->url_map);            /* guidance: map+cards; otherwise map-only so cruise still draws */
    }
""", """    /* VU/V62: no route-driven showUI. VT's /map switching was falsified on the car:
     * cruise drew nothing and a route transition could throw Amap back to its main page. */
""")
replace_once(inside, """    if (kind == OP_PICTURE && !shown++) {
      p->route_was = p->route;
      if (p->route == 1 && p->url_prime[0]) {                  /* VT: only guidance needs the card-layout prime */
        show(p, p->url_prime);
        p->prime_at = FN(u32 (*)(void), p->does[DO_TICKS])();
        p->prime_step = 1;
      } else show(p, p->route == 1 || !p->url_map[0] ? p->url : p->url_map);
    }
""", """    if (kind == OP_PICTURE && !shown++) {
      /* VQ/V58 startup restored verbatim: prime first, then the root URL after 400 ms. */
      if (p->url_prime[0]) {
        show(p, p->url_prime);
        p->prime_at = FN(u32 (*)(void), p->does[DO_TICKS])();
        p->prime_step = 1;
      } else show(p, p->url);
    }
""")

mapc = dst_repo / "core" / "map.c"
replace_once(mapc, "enum { MAP_W = 960, MAP_H = 720 };                     /* VT/V61: 1.5x the 640x480 layer on both axes, so the phone draws every element ~65% smaller; display.c reduces it back, still filling the layer */",
             "enum { MAP_W = 960, MAP_H = 720 };                     /* VU/V62 keeps VT's user-selected 65% uniform scale: 960x720 -> 640x480, still full-bleed */")
replace_once(mapc, """static const char URL_MAP[] = "maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no";
""", "")
replace_once(mapc, """_Static_assert(sizeof(URL_MAP) <= sizeof(((inside *)0)->url_map), "URL_MAP must fit inside.url_map without truncation");
""", "")
replace_once(mapc, """    fmt(p->url_map, sizeof p->url_map, "%s", URL_MAP);           /* VT: map-only scene for cruise */
""", """    /* VU/V62: url_map is deliberately left empty; no cruise /map request is sent. */
""")
replace_once(mapc, """    u32 route_init[2] = { (u32)carplay_route, (u32)carplay_route };   /* VT: route + route_was start equal, so the first frame is not treated as a change */
    int ok = dipo_poke(AT(width), &p->width, bytes) && dipo_poke(AT(key_url), p->key_url, text_bytes) && dipo_poke(AT(url_map), p->url_map, sizeof p->url_map) && dipo_poke(AT(route), route_init, 8) && dipo_poke(AT(ring), &ring, 4) && dipo_poke(AT(room), &at, 4);      /* room is last: with it, all is there */
""", """    int ok = dipo_poke(AT(width), &p->width, bytes) && dipo_poke(AT(key_url), p->key_url, text_bytes) && dipo_poke(AT(ring), &ring, 4) && dipo_poke(AT(room), &at, 4);      /* room is last: with it, all is there */
""")
replace_once(mapc, """  if (there) {                                         /* VT: keep the injected route state fresh for the scene switch */
    static u32 route_sent = ~0u;
    u32 r = (u32)carplay_route;
    if (r != route_sent) { route_sent = r; dipo_poke(AT(route), &r, 4); }
  }
""", """  /* VU/V62: carplay_route remains DiPO's read-only state; it never triggers a scene change here. */
""")

inside_h = dst_repo / "core" / "inside.h"
replace_once(inside_h, """  char url_map[96];                                    /* VT: map-only scene (/map) so cruise can keep a map without a route */
  volatile u32 route, route_was;                       /* VT: map.c mirrors carplay_route; the scene is switched whenever it changes */
""", """  char url_map[96];                                    /* VU: reserved/zero; VT's /map behavior removed, layout kept ABI-stable */
  volatile u32 route, route_was;                       /* VU: unused; route changes never issue showUI */
""")

# Add a regression story first; it must fail against the old VT/V61 binary.
test = dst_repo / "tests" / "test_vt.py"
replace_once(test, '"keyfix", "keyfix_new", "vtdual"]', '"keyfix", "keyfix_new", "vustable"]')
replace_once(test, """    check("VT: cruise (route 0) selects the /map scene so the cluster keeps a map without a route",
          sh_urls and set(sh_urls) == {"maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"}, sh_urls)
""", """    check("VU: cold start uses VQ root+prime, never the real-car-falsified /map scene",
          sh_urls[:2] == ["maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no",
                          "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"] and
          "maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no" not in sh_urls, sh_urls)
""")
replace_once(test, """def vtdual():
    """ + '"""' + """VT/V61: guidance<->cruise scene switching driven by carplay_route.""" + '"""' + """
    map_on(60, pictures=100); advance(1200); live()
    until(lambda: props["dim"] == 5, 4000); until(lambda: Dim.given >= 1, 6000); advance(400)
    ROOT = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
    MAP = "maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
    def urls():
        return [c["params"].get("url") for c in Dim.commands if c.get("type") == "showUI" and c.get("params", {}).get("uuid") == Dim.told["displays"][-1]["uuid"]]
    check("VT dual: cruise starts on /map", urls() and set(urls()) == {MAP}, urls())
    Car.put(0xD03B0, 0x206000); Car.put(0x206008, 1); advance(1000)
    check("VT dual: carplay reads route 1 (iPhone guiding)", now_is("route") == (1,), props)
    check("VT dual: entering guidance switches to the root card scene", ROOT in urls(), urls())
    Car.put(0x206008, 0); advance(1000)
    check("VT dual: leaving guidance switches back to /map for cruise", urls() and urls()[-1] == MAP, urls())
""", """def vustable():
    """ + '"""' + """VU/V62: cold start and route flaps must not alter Amap's active scene.""" + '"""' + """
    map_on(60, pictures=100); advance(1200); live()
    until(lambda: props["dim"] == 5, 4000); until(lambda: Dim.given >= 1, 6000); advance(500)
    ROOT = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
    PRIME = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no"
    MAP = "maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
    def urls():
        return [c["params"].get("url") for c in Dim.commands if c.get("type") == "showUI" and c.get("params", {}).get("uuid") == Dim.told["displays"][-1]["uuid"]]
    check("VU stable: first plug uses the VQ prime then root URL", urls()[:2] == [PRIME, ROOT], urls())
    check("VU stable: no /map command is sent at cold start", MAP not in urls(), urls())
    Car.put(0xD03B0, 0x206000); Car.put(0x206008, 1); advance(1000)
    check("VU stable: route 1 is still read normally", now_is("route") == (1,), props)
    settled = len(urls())
    for route in (0, 1, 2, 0, 1):
        Car.put(0x206008, route); advance(250)
    check("VU stable: route transitions/flaps issue no extra showUI and cannot throw Amap back", len(urls()) == settled, urls())
    check("VU stable: /map is never issued during navigation", MAP not in urls(), urls())
""")

# App identity VU/V62.
conf = dst_app / "app.conf"
c = conf.read_text(encoding="utf-8")
for old, new in [("CarPlayVT.exe", "CarPlayVU.exe"), ("Version         = 61", "Version         = 62"),
                 ("1.0.4-VT-V61", "1.0.4-VU-V62")]:
    assert old in c, old
    c = c.replace(old, new)
conf.write_text(c, encoding="utf-8")
qml = dst_app / "qml" / "main.qml"
replace_once(qml, 'appVersion: "VT-V61"', 'appVersion: "VU-V62"')

print("VU repo:", dst_repo)
print("VU app :", dst_app)
print("MAKE_VU_V62_OK")
