import os, json, hashlib, re, sys
sys.stdout.reconfigure(encoding="utf-8")
R = r"<LOCAL_USER>\AppData\Local\Temp\sensus_final"
REPO = os.path.join(R, "carplay_core_vp_repo")
APP = r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VP_App"
BASE = json.load(open(os.path.join(R, "vk_v52_baseline_hashes_for_vp.json"), encoding="utf-8"))
h = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
for rel, old in BASE["core"].items():
    assert h(os.path.join(REPO, rel)) == old, f"VK core baseline changed before patch: {rel}"
for rel, old in BASE["app_files"].items():
    assert h(os.path.join(APP, rel)) == old, f"VK app baseline changed before patch: {rel}"

def edit(path, pairs):
    s = open(path, encoding="utf-8").read()
    for old, new in pairs:
        assert s.count(old) == 1, f"{path}: anchor count {s.count(old)} for {old[:100]!r}"
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="\n").write(s)
    print("edited", path)

# 1. New injected-structure keys; bump the ABI magic because inside.c/inside.h change.
edit(os.path.join(REPO, "core", "inside.h"), [
    ("enum { INSIDE_MAGIC = 0x50414D37,", "enum { INSIDE_MAGIC = 0x50414D38,"),
    ('  char key_suggest[24], sug0[32], sug1[36], sug2[48], sug3[8];                            /* VK: top-level altScreenSuggestUIURLs */\n',
     '  char key_suggest[24], sug0[32], sug1[36], sug2[48], sug3[8];                            /* VK: top-level altScreenSuggestUIURLs */\n'
     '  char key_panels[16], key_ivs[20], key_z[8];                                              /* VP: U10 root displayPanels */\n'),
])

# 2. U10 displayPanels semantics, adapted only to DiPO's native main display and VK's cluster values.
helpers = r'''/* VP: U10's root displayPanels contract. The main panel is copied from DiPO's real main display;
 * the cluster panel uses VK's own V90 uuid, dimensions and physical size. No XC60 geometry is imported. */
HERE static u32 panel_stream(inside *p, u32 uuid)
{
  u32 d = dictionary(p);
  if (d) {
    FN(f3, LIB(DICT_SET))(d, LIB(K_UUID), uuid);
    number_as(p, d, p->key_x, 0); number_as(p, d, p->key_y, 0); number_as(p, d, p->key_z, 0);
  }
  return d;
}
HERE static u32 display_panel(inside *p, u32 main)
{
  int e = 0;
  u32 wide = p->width, high = p->height, phys_w = p->wide_mm, phys_h = p->high_mm;
  u32 uuid = main ? FN(f2, LIB(DICT_GET))(main, LIB(K_UUID)) : text(p, p->id);
  if (main) {
    wide = FN(g3, LIB(DICT_NUMBER))(main, LIB(K_WIDTH), (u32)&e); if (e) return 0;
    high = FN(g3, LIB(DICT_NUMBER))(main, LIB(K_HEIGHT), (u32)&e); if (e) return 0;
    phys_w = FN(g3, LIB(DICT_NUMBER))(main, LIB(K_WIDE), (u32)&e); if (e) return 0;
    phys_h = FN(g3, LIB(DICT_NUMBER))(main, LIB(K_HIGH), (u32)&e); if (e) return 0;
  }
  u32 d = uuid ? dictionary(p) : 0, key = d ? text(p, p->key_uid) : 0;
  if (!d || !key) { drop(p, key); drop(p, d); if (!main) drop(p, uuid); return 0; }
  FN(f3, LIB(DICT_SET))(d, key, uuid); drop(p, key);
  number(p, d, K_WIDTH, wide); number(p, d, K_HEIGHT, high); number(p, d, K_WIDE, phys_w); number(p, d, K_HIGH, phys_h);
  if (main) {
    u32 props = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES));
    key = text(p, p->key_props);
    if (props && key) FN(f3, LIB(DICT_SET))(d, key, props);
    drop(p, key); drop(p, props);
  } else {
    const char *props[2] = { p->prop_ic, p->prop_si };
    string_list(p, d, p->key_props, props, 2);
  }
  u32 streams = FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES)), vs = panel_stream(p, uuid);
  key = text(p, p->key_ivs);
  if (streams && vs && key) {
    FN(f2, LIB(LIST_ADD))(streams, vs); FN(f3, LIB(DICT_SET))(d, key, streams);
  }
  drop(p, key); drop(p, vs); drop(p, streams);
  if (!main) drop(p, uuid);
  return d;
}
HERE static void display_panels(inside *p, u32 answer, u32 screens)
{
  u32 key = text(p, p->key_panels);
  if (!key || FN(f2, LIB(DICT_GET))(answer, key)) { drop(p, key); return; }
  int e = 0;
  u32 main = FN(f4, LIB(LIST_TYPED))(screens, 0, FN(u32 (*)(void), LIB(DICT_TYPE))(), (u32)&e);
  u32 panels = !e && main ? FN(f3, LIB(LIST_NEW))(0, 0, LIB(LIST_VALUES)) : 0;
  u32 a = panels ? display_panel(p, main) : 0, b = panels ? display_panel(p, 0) : 0;
  if (panels && a && b) {
    FN(f2, LIB(LIST_ADD))(panels, a); FN(f2, LIB(LIST_ADD))(panels, b);
    FN(f3, LIB(DICT_SET))(answer, key, panels);
  } else p->error = 1;
  drop(p, b); drop(p, a); drop(p, panels); drop(p, key);
}

/* copyProperty(server, name, qualifier, error, ours): asked for "vehicleInformation"'''
edit(os.path.join(REPO, "core", "inside.c"), [
    ('/* copyProperty(server, name, qualifier, error, ours): asked for "vehicleInformation"', helpers),
    ('  if (areas(p, d)) FN(f2, LIB(LIST_ADD))(screens, d); else p->error = 1;',
     '  if (areas(p, d)) { display_panels(p, answer, screens); FN(f2, LIB(LIST_ADD))(screens, d); } else p->error = 1;'),
])

# 3. U10 default map+turn+ETA URL and direct first-frame showUI. VK V90 geometry/FPS stay untouched.
edit(os.path.join(REPO, "core", "map.c"), [
    (' * - URL: explicit topAligned + showETA=yes + showSpeedLimit=no (no Apple-only showCompass key, works for Amap via CPSInstrumentClusterCardViewController). */\n'
     'static const char URL[] = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no";\n'
     'static const char URL_PRIME[] = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no";\n'
     '_Static_assert(sizeof(URL) <= sizeof(((inside *)0)->url), "URL must fit inside.url without truncation");\n'
     '_Static_assert(sizeof(URL_PRIME) <= sizeof(((inside *)0)->url_prime), "URL_PRIME must fit inside.url_prime without truncation");',
     ' * - VP: U10 default map + top turn card + ETA URL, verbatim; no Right->Center prime and no bundled keyframe. */\n'
     'static const char URL[] = "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes";\n'
     '_Static_assert(sizeof(URL) <= sizeof(((inside *)0)->url), "URL must fit inside.url without truncation");'),
    ('    fmt(p->url_prime, sizeof p->url_prime, "%s", URL_PRIME);',
     '    p->url_prime[0] = 0;                         /* VP: U10 sends the target URL once on the first 111 picture */'),
    ('    fmt(p->sug2, sizeof p->sug2, "maps:/car/instrumentcluster/instructioncard"); fmt(p->sug3, sizeof p->sug3, "maps:/");',
     '    fmt(p->sug2, sizeof p->sug2, "maps:/car/instrumentcluster/instructioncard"); fmt(p->sug3, sizeof p->sug3, "maps:/");\n'
     '    fmt(p->key_panels, sizeof p->key_panels, "displayPanels"); fmt(p->key_ivs, sizeof p->key_ivs, "initialVideoStreams");\n'
     '    fmt(p->key_z, sizeof p->key_z, "zIndex");'),
])

# 4. Version identity only; all other VK shell/QML/assets remain byte-identical.
ap = os.path.join(APP, "app.conf")
s = open(ap, encoding="utf-8").read()
s = re.sub(r"(?m)^ViewProcess\s*=.*$", "ViewProcess     = CarPlayVP.exe", s)
s = re.sub(r"(?m)^Version\s*=.*$", "Version         = 57", s)
s = re.sub(r"(?m)^VersionName\s*=.*$", "VersionName     = 1.0.4-VP-V57", s)
open(ap, "w", encoding="utf-8", newline="\n").write(s)
qp = os.path.join(APP, "qml", "main.qml")
s = open(qp, encoding="utf-8").read()
assert s.count("VK-V52") == 1 and s.count("VK · V52") == 1
s = s.replace("VK-V52", "VP-V57").replace("VK · V52", "VP · V57")
open(qp, "w", encoding="utf-8", newline="\n").write(s)

allowed_core = {"core/inside.h", "core/inside.c", "core/map.c"}
allowed_app = {"app.conf", "qml/main.qml"}
for rel, old in BASE["core"].items():
    now = h(os.path.join(REPO, rel))
    if rel not in allowed_core: assert now == old, f"out-of-scope core change: {rel}"
for rel, old in BASE["app_files"].items():
    now = h(os.path.join(APP, rel))
    if rel not in allowed_app: assert now == old, f"out-of-scope app change: {rel}"

# Critical source gates.
mc = open(os.path.join(REPO, "core", "map.c"), encoding="utf-8").read()
ic = open(os.path.join(REPO, "core", "inside.c"), encoding="utf-8").read()
assert 'maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes' in mc
assert "rightAligned" not in mc and "URL_PRIME" not in mc
assert "enum { SAFE_X = 128, SAFE_Y = 2, SAFE_W = 384, SAFE_H = 474 };" in mc
assert "p->width = MAP_W; p->height = MAP_H; p->wide_mm = 140; p->high_mm = 105; p->fps = 30;" in mc
assert "display_panels(p, answer, screens)" in ic
assert 'fmt(p->key_panels, sizeof p->key_panels, "displayPanels")' in mc
print("VP/V57 SOURCE GATES PASSED: VK base + U10 displayPanels/default URL/direct showUI only")
