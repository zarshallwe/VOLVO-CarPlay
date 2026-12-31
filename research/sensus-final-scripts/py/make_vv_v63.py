#!/usr/bin/env python3
"""Prepare VV/V63 from VU/V62. --tests-only adds the falsification test without patching product code."""
import os
import shutil
import sys
from pathlib import Path

BASE = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
SRC = BASE / "carplay_core_vu_repo"
DST = BASE / "carplay_core_vv_repo"
APP_SRC = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VU_App")
APP_DST = APP_SRC.with_name("CarPlayUltra_VV_App")
TESTS_ONLY = "--tests-only" in sys.argv

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise RuntimeError(f"{path}: expected one match, got {text.count(old)} for {old[:90]!r}")
    path.write_text(text.replace(old, new), encoding="utf-8")

# Add the new ARM story and make the common map negotiation assertions describe V63.
t = DST / "tests" / "test_vt.py"
replace(t, '"keyfix", "keyfix_new", "vustable"]', '"keyfix", "keyfix_new", "vustable", "vvrecovery"]')
replace(t, 'with ThreadPoolExecutor(min(len(STORIES), os.cpu_count() or 1)) as pool:', 'with ThreadPoolExecutor(min(2, len(STORIES), os.cpu_count() or 1)) as pool:')
replace(t,
'''    check("VQ: UQ/V32 compact safeArea (168,8,304,414), physical 110x83 mm (the single-row black turn bar + ETA bar verified in the car)",
          (v := screen["viewAreas"][0]) and (v["safeArea"]["originXPixels"], v["safeArea"]["originYPixels"], v["safeArea"]["widthPixels"], v["safeArea"]["heightPixels"]) == (252, 12, 456, 621) and v["safeArea"]["originXPixels"] + v["safeArea"]["widthPixels"]/2 == 480 and (screen["widthPhysical"], screen["heightPhysical"]) == (165, 124) and screen["initialViewArea"] == 0, screen)''',
'''    check("VV: A wide single-row safeArea (192,3,576,711), VK/VP edge geometry x1.5 with 2-4 output-pixel anti-clipping margins",
          (v := screen["viewAreas"][0]) and (v["safeArea"]["originXPixels"], v["safeArea"]["originYPixels"], v["safeArea"]["widthPixels"], v["safeArea"]["heightPixels"]) == (192, 3, 576, 711) and v["safeArea"]["originXPixels"] + v["safeArea"]["widthPixels"]/2 == 480 and 720 - (v["safeArea"]["originYPixels"] + v["safeArea"]["heightPixels"]) == 6 and (screen["widthPhysical"], screen["heightPhysical"]) == (165, 124) and screen["initialViewArea"] == 0, screen)
    check("VV: the cluster declares all three real content URLs while runtime scene selection stays fixed",
          screen.get("altScreenURLs") == ["maps:/car/instrumentcluster", "maps:/car/instrumentcluster/map", "maps:/car/instrumentcluster/instructioncard"], screen.get("altScreenURLs"))''')
replace(t,
'''def lose():
    """the app is behind by more than the ring has: the pictures in between are gone"""
    at = Dim.ROOM + bytes(uc.mem_read(Dim.ROOM, 8192)).index(Dim.settings) + 512; w32(at, u32(at) + 0x200000)
def lost_one(answers):
    map_on(60); advance(1200); live(); until(lambda: props["dim"] == 5, 3000); advance(1500)
    Dim.answers = answers; lose(); check("a picture of the map is gone: that is noticed", until(lambda: "a whole one is needed" in the_log(), 500), the_log()[-600:])
def asked_for(): return [c for c in Dim.commands if c["type"] == "forceKeyFrame"]''',
'''def lose():
    """the app is behind by more than the ring has: the pictures in between are gone"""
    at = Dim.ROOM + bytes(uc.mem_read(Dim.ROOM, 8192)).index(Dim.settings) + 512; w32(at, u32(at) + 0x200000)
recovery_from = 0
def lost_one(answers):
    global recovery_from
    map_on(60); advance(1200); live(); until(lambda: props["dim"] == 5, 3000); advance(1500)
    recovery_from = len([c for c in Dim.commands if c["type"] == "forceKeyFrame"])
    Dim.answers = answers; lose(); check("a picture of the map is gone: that is noticed", until(lambda: "a whole one is needed" in the_log(), 500), the_log()[-600:])
def asked_for(): return [c for c in Dim.commands if c["type"] == "forceKeyFrame"][recovery_from:]''')

vv_test = r'''

def vvrecovery():
    """VV/V63: startup scene selection is followed by cluster keyframes; route flaps remain inert."""
    map_on(60, pictures=100); advance(1200); live()
    until(lambda: props["dim"] == 5, 4000); until(lambda: Dim.given >= 1, 6000); advance(500)
    ROOT = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
    PRIME = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no"
    uuid = Dim.told["displays"][-1]["uuid"]
    def commands():
        out = []
        for c in Dim.commands:
            if c.get("params", {}).get("uuid") != uuid or c.get("type") not in ("showUI", "forceKeyFrame"):
                continue
            out.append((c["type"], c["params"].get("url") if c["type"] == "showUI" else uuid))
        return out
    want = [("showUI", PRIME), ("forceKeyFrame", uuid), ("showUI", ROOT), ("forceKeyFrame", uuid)]
    check("VV recovery: each startup showUI is immediately paired with forceKeyFrame for the SAME cluster UUID", commands()[:4] == want, commands())
    check("VV recovery: no /map or instructioncard runtime scene is issued", all("/map" not in x[1] and "/instructioncard" not in x[1] for x in commands() if x[0] == "showUI"), commands())
    Car.put(0xD03B0, 0x206000); Car.put(0x206008, 1); advance(1000)
    check("VV recovery: route state remains readable", now_is("route") == (1,), props)
    settled = len(commands())
    for route in (0, 1, 2, 0, 1):
        Car.put(0x206008, route); advance(250)
    check("VV recovery: route flaps add no showUI and no forceKeyFrame", len(commands()) == settled, commands())
'''
replace(t, '\n\ndef vhflow():', vv_test + '\n\ndef vhflow():')

if not TESTS_ONLY:
    # Keep the injected structure ABI-sized, but use 20 bytes of the old reserved url_map buffer.
    h = DST / "core" / "inside.h"
    replace(h, 'INSIDE_MAGIC = 0x50414D38', 'INSIDE_MAGIC = 0x50414D39')
    replace(h, 'char url_map[96];                                    /* VU: reserved/zero; VT\'s /map behavior removed, layout kept ABI-stable */',
               'char key_alt_urls[20], reserved_urls[76];            /* VV: per-screen altScreenURLs; remaining bytes reserved/zero */')

    m = DST / "core" / "map.c"
    replace(m, 'enum { SAFE_X = 252, SAFE_Y = 12, SAFE_W = 456, SAFE_H = 621 };   /* VT: VQ\'s (168,8,304,414) x1.5, so the cards keep the same relative layout on the 960x720 canvas */',
               'enum { SAFE_X = 192, SAFE_Y = 3, SAFE_W = 576, SAFE_H = 711 };   /* VV A: VK/VP (128,2,384,474) x1.5; wide single-row, top/bottom flush with 2-4 output px anti-clipping margins */')
    replace(m, '    /* VU/V62: url_map is deliberately left empty; no cruise /map request is sent. */',
               '    fmt(p->key_alt_urls, sizeof p->key_alt_urls, "altScreenURLs");   /* VV: advertise all three contents; never switch them on carplay_route */')
    replace(m, '    int ok = dipo_poke(AT(width), &p->width, bytes) && dipo_poke(AT(key_url), p->key_url, text_bytes) && dipo_poke(AT(ring), &ring, 4) && dipo_poke(AT(room), &at, 4);      /* room is last: with it, all is there */',
               '    int ok = dipo_poke(AT(width), &p->width, bytes) && dipo_poke(AT(key_url), p->key_url, text_bytes) && dipo_poke(AT(key_alt_urls), p->key_alt_urls, sizeof p->key_alt_urls) && dipo_poke(AT(ring), &ring, 4) && dipo_poke(AT(room), &at, 4);      /* key_alt_urls is outside text_bytes; room is last: with it, all is there */')

    c = DST / "core" / "inside.c"
    old_show = '''HERE static void show(inside *p, const char *u)
{
  u32 d = dictionary(p), params = dictionary(p);
  if (d && params) {
    word(p, d, LIB(K_TYPE), p->show); word(p, params, LIB(K_UUID), p->id); word(p, params, LIB(K_URL), u);
    FN(f3, LIB(DICT_SET))(d, LIB(K_PARAMS), params);
    FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0);
  }
  drop(p, params); drop(p, d);
}'''
    new_show = '''HERE static void force_key(inside *p)
{
  u32 d = dictionary(p), params = dictionary(p);
  if (d && params) {
    FN(f3, LIB(DICT_SET))(d, LIB(K_TYPE), LIB(K_FORCE_KEY)); word(p, params, LIB(K_UUID), p->id);
    FN(f3, LIB(DICT_SET))(d, LIB(K_PARAMS), params);
    FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0);
  }
  drop(p, params); drop(p, d);
}

HERE static void show(inside *p, const char *u)
{
  u32 d = dictionary(p), params = dictionary(p);
  if (d && params) {
    word(p, d, LIB(K_TYPE), p->show); word(p, params, LIB(K_UUID), p->id); word(p, params, LIB(K_URL), u);
    FN(f3, LIB(DICT_SET))(d, LIB(K_PARAMS), params);
    FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0);
  }
  drop(p, params); drop(p, d);
  /* VV: DiPlay/yuedizhibo pair a cluster content request with a keyframe for that same UUID. */
  force_key(p);
}'''
    replace(c, old_show, new_show)
    old_key = '''    if (p->key_wanted) {
      u32 d = dictionary(p), params = dictionary(p);   /* which screen is meant is said in "params": beside the type it is not read, and the iPhone sends one of the middle screen */
      p->key_wanted = 0;
      if (d && params) {
        FN(f3, LIB(DICT_SET))(d, LIB(K_TYPE), LIB(K_FORCE_KEY)); word(p, params, LIB(K_UUID), p->id);
        FN(f3, LIB(DICT_SET))(d, LIB(K_PARAMS), params);
        FN(f4, LIB(SEND_COMMAND))(p->session, d, 0, 0);
      }
      drop(p, params); drop(p, d);
    }'''
    new_key = '''    if (p->key_wanted) {
      p->key_wanted = 0;                               /* which screen is meant is said in params; never fall back to the middle screen */
      force_key(p);
    }'''
    replace(c, old_key, new_key)
    replace(c,
'''  if (areas(p, d)) { display_panels(p, answer, screens); FN(f2, LIB(LIST_ADD))(screens, d); } else p->error = 1;''',
'''  const char *alt_urls[3] = { p->sug0, p->sug1, p->sug2 };
  string_list(p, d, p->key_alt_urls, alt_urls, 3);      /* VV: root + /map + /instructioncard, matching OCBM's complete allowlist */
  if (areas(p, d)) { display_panels(p, answer, screens); FN(f2, LIB(LIST_ADD))(screens, d); } else p->error = 1;''')

    if APP_DST.exists():
        shutil.rmtree(APP_DST)
    shutil.copytree(APP_SRC, APP_DST)
    replace(APP_DST / "app.conf", 'ViewProcess     = CarPlayVU.exe', 'ViewProcess     = CarPlayVV.exe')
    replace(APP_DST / "app.conf", 'Version         = 62', 'Version         = 63')
    replace(APP_DST / "app.conf", 'VersionName     = 1.0.4-VU-V62', 'VersionName     = 1.0.4-VV-V63')
    replace(APP_DST / "qml" / "main.qml", 'property string appVersion: "VU-V62"', 'property string appVersion: "VV-V63"')

print(("VV tests-only tree ready: " if TESTS_ONLY else "VV/V63 source and app ready: ") + str(DST))
print("APP_PKG=" + str(APP_SRC / "build" / "pkg") if TESTS_ONLY else "APP_PKG=" + str(APP_DST / "build" / "pkg"))
