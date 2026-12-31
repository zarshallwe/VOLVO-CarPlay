# -*- coding: utf-8 -*-
import pathlib, hashlib
R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
vq = R / "carplay_core_vq_repo" / "core"
vt = R / "carplay_core_vt_repo" / "core"
vu = R / "carplay_core_vu_repo" / "core"

def text(root, name):
    return (root / name).read_text(encoding="utf-8")

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

# The two unrelated VT improvements must remain byte-identical.
assert sha(vt / "carplay.c") == sha(vu / "carplay.c"), "OK-key self-healing changed"
assert sha(vt / "display.c") == sha(vu / "display.c"), "65% downsampler changed"

vqi = text(vq, "inside.c")
vui = text(vu, "inside.c")
def first_frame(source):
    start = source.index("    if (kind == OP_PICTURE && !shown++) {")
    end = source.index("    if (kind == OP_PICTURE || kind == OP_SETTINGS)", start)
    return source[start:end]
# VU adds one explanatory comment, so compare executable lines only.
def executable(block):
    return "\n".join(line for line in block.splitlines() if not line.strip().startswith("/*") and not line.strip().startswith("*") and "VQ/V58 startup restored" not in line)
assert executable(first_frame(vqi)) == executable(first_frame(vui)), "first-frame behavior differs from VQ"
assert "p->route == 1" not in vui and "p->route != p->route_was" not in vui
assert "p->url_map[0]" not in vui

vum = text(vu, "map.c")
assert "MAP_W = 960, MAP_H = 720" in vum
assert "p->wide_mm = 165; p->high_mm = 124" in vum
assert "SAFE_X = 252, SAFE_Y = 12, SAFE_W = 456, SAFE_H = 621" in vum
assert "URL_MAP" not in vum and "AT(route)" not in vum and "route_sent" not in vum
assert 'maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no' in vum
assert 'maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no' in vum

app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VU_App")
conf = (app / "app.conf").read_text(encoding="utf-8")
assert "CarPlayVU.exe" in conf and "Version         = 62" in conf and "1.0.4-VU-V62" in conf
qml = (app / "qml" / "main.qml").read_text(encoding="utf-8")
assert 'appVersion: "VU-V62"' in qml
print("VU_SOURCE_VERIFICATION_PASSED")
print("inside.c first-frame executable behavior = VQ/V58")
print("carplay.c OK-key self-healing = VT/V61 byte-identical")
print("display.c 65% downsampler = VT/V61 byte-identical")
print("No /map URL, route poke, or route-driven showUI remains")
