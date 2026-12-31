# -*- coding: utf-8 -*-
"""Build the VQ/V58 tree: VK behaviour (URL + Right prime) + VP displayPanels + UQ/V32 compact-card geometry.
Only core/map.c is changed in the core repo; inside.c/inside.h keep VP's displayPanels untouched."""
import pathlib, shutil, sys

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
src_repo = R / "carplay_core_vp_repo"
dst_repo = R / "carplay_core_vq_repo"
src_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VP_App")
dst_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VQ_App")

if dst_repo.exists():
    sys.exit("vq repo already exists; refusing to overwrite an unknown state")
shutil.copytree(src_repo, dst_repo)
if dst_app.exists():
    sys.exit("vq app already exists; refusing to overwrite an unknown state")
shutil.copytree(src_app, dst_app, ignore=shutil.ignore_patterns("build"))

map_c = dst_repo / "core" / "map.c"
t = map_c.read_text(encoding="utf-8")
orig = t

t = t.replace("enum { SAFE_X = 128, SAFE_Y = 2, SAFE_W = 384, SAFE_H = 474 };",
              "enum { SAFE_X = 168, SAFE_Y = 8, SAFE_W = 304, SAFE_H = 414 };")
t = t.replace('static const char URL[] = "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes";',
              'static const char URL[] = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no";\n'
              'static const char URL_PRIME[] = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no";')
t = t.replace('_Static_assert(sizeof(URL) <= sizeof(((inside *)0)->url), "URL must fit inside.url without truncation");',
              '_Static_assert(sizeof(URL) <= sizeof(((inside *)0)->url), "URL must fit inside.url without truncation");\n'
              '_Static_assert(sizeof(URL_PRIME) <= sizeof(((inside *)0)->url_prime), "URL_PRIME must fit inside.url_prime without truncation");')
t = t.replace("p->width = MAP_W; p->height = MAP_H; p->wide_mm = 140; p->high_mm = 105; p->fps = 30;",
              "p->width = MAP_W; p->height = MAP_H; p->wide_mm = 110; p->high_mm = 83; p->fps = 30;")
t = t.replace("p->url_prime[0] = 0;                         /* VP: U10 sends the target URL once on the first 111 picture */",
              'fmt(p->url_prime, sizeof p->url_prime, "%s", URL_PRIME);   /* VQ: VK Right->Center prime restored, cluster gets navigation at plug-in */')
t = t.replace(" * - VP: U10 default map + top turn card + ETA URL, verbatim; no Right->Center prime and no bundled keyframe. */",
              " * - VQ/V58: VK URL + Right prime restored (VK stability, cluster owns navigation from plug-in);\n"
              " *   UQ/V32 compact black-bar geometry (168,8,304,414) / 110x83 mm; VP displayPanels kept in inside.c. */")
assert t != orig
for needle in ('SAFE_X = 168, SAFE_Y = 8, SAFE_W = 304, SAFE_H = 414',
               'showSpeedLimit=no', 'URL_PRIME', 'wide_mm = 110; p->high_mm = 83',
               'fmt(p->url_prime, sizeof p->url_prime, "%s", URL_PRIME);'):
    assert needle in t, needle
assert "p->url_prime[0] = 0" not in t
assert "maneuverLayout=topAligned&showETA=yes\"" not in t
map_c.write_text(t, encoding="utf-8")

conf = dst_app / "app.conf"
c = conf.read_text(encoding="utf-8")
c = c.replace("ViewProcess     = CarPlayVP.exe", "ViewProcess     = CarPlayVQ.exe")
c = c.replace("Version         = 57", "Version         = 58")
c = c.replace("VersionName     = 1.0.4-VP-V57", "VersionName     = 1.0.4-VQ-V58")
assert "CarPlayVQ.exe" in c and "Version         = 58" in c and "1.0.4-VQ-V58" in c
conf.write_text(c, encoding="utf-8")

qml = dst_app / "qml" / "main.qml"
q = qml.read_text(encoding="utf-8")
assert 'appVersion: "VP-V57"' in q
q = q.replace('appVersion: "VP-V57"', 'appVersion: "VQ-V58"')
qml.write_text(q, encoding="utf-8")

print("VQ repo:", dst_repo)
print("VQ app :", dst_app)
print("--- map.c key lines ---")
for i, line in enumerate(t.splitlines(), 1):
    if any(k in line for k in ("SAFE_X", "static const char URL", "wide_mm", "url_prime", "VQ/V58")):
        print(i, line.strip())
print("--- app.conf ---")
print(c)
print("MAKE_VQ_OK")
