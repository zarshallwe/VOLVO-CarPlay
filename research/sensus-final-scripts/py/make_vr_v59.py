# -*- coding: utf-8 -*-
"""VR/V59 experiment: same as VQ but the instrument-cluster scene is /map (itemType 1, map only).
Goal: test whether AMap keeps a cluster map during cruise with the map-only scene instead of root anyContent."""
import pathlib, shutil, sys

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
src_repo = R / "carplay_core_vq_repo"
dst_repo = R / "carplay_core_vr_repo"
src_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VQ_App")
dst_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VR_App")
if dst_repo.exists() or dst_app.exists():
    sys.exit("VR tree already exists; refusing to overwrite")
shutil.copytree(src_repo, dst_repo)
shutil.copytree(src_app, dst_app, ignore=shutil.ignore_patterns("build"))

URL = "maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
PRIME = "maps:/car/instrumentcluster/map?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no"

map_c = dst_repo / "core" / "map.c"
t = map_c.read_text(encoding="utf-8")
t = t.replace('static const char URL[] = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no";',
              f'static const char URL[] = "{URL}";')
t = t.replace('static const char URL_PRIME[] = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no";',
              f'static const char URL_PRIME[] = "{PRIME}";')
t = t.replace(" * - VQ/V58: VK URL + Right prime restored (VK stability, cluster owns navigation from plug-in);",
              " * - VR/V59 experiment: itemType 1 map-only scene (/map) instead of root anyContent, to test cruise map availability;")
assert '/instrumentcluster/map?showETA=yes' in t and 'rightAligned' in t
map_c.write_text(t, encoding="utf-8")

conf = dst_app / "app.conf"
c = conf.read_text(encoding="utf-8")
c = c.replace("ViewProcess     = CarPlayVQ.exe", "ViewProcess     = CarPlayVR.exe")
c = c.replace("Version         = 58", "Version         = 59")
c = c.replace("VersionName     = 1.0.4-VQ-V58", "VersionName     = 1.0.4-VR-V59")
assert "CarPlayVR.exe" in c and "Version         = 59" in c and "1.0.4-VR-V59" in c
conf.write_text(c, encoding="utf-8")

qml = dst_app / "qml" / "main.qml"
q = qml.read_text(encoding="utf-8")
assert 'appVersion: "VQ-V58"' in q
qml.write_text(q.replace('appVersion: "VQ-V58"', 'appVersion: "VR-V59"'), encoding="utf-8")

# tests: clone VQ's, only the URL expectations change
tsrc = dst_repo / "tests" / "test_vq.py"
tdst = dst_repo / "tests" / "test_vr.py"
s = tsrc.read_text(encoding="utf-8")
s = s.replace("maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no", URL)
s = s.replace("maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no", PRIME)
s = s.replace('check("VQ: VK URL with showSpeedLimit=no restored verbatim"', 'check("VR: map-only itemType 1 URL with ETA + showSpeedLimit=no"')
s = s.replace('check("VQ: VK Right->Center prime restored: prime goes first, then the topAligned URL; no loop"',
              'check("VR: map-only Right->Center prime first, then the topAligned map URL; no loop"')
tdst.write_text(s, encoding="utf-8")
print("VR repo:", dst_repo)
print("VR app :", dst_app)
print("URL  :", URL)
print("PRIME:", PRIME)
print("MAKE_VR_OK")
