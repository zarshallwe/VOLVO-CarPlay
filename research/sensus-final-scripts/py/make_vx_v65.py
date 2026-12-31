import hashlib
import json
import re
import shutil
from pathlib import Path

R = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
VW = R / "carplay_core_vw_repo"
VV = R / "carplay_core_vv_repo"
VX = R / "carplay_core_vx_repo"
APPS = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38")
APP_W = APPS / "CarPlayUltra_VW_App"
APP_X = APPS / "CarPlayUltra_VX_App"
VM_MAP = R / "carplay_core_vg_repo/backups_vm_before_vn/core_map.c"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
text = lambda p: Path(p).read_text(encoding="utf-8")

for p in (VX, APP_X):
    assert not p.exists(), f"Refuse to overwrite existing target: {p}"
for p in (VW, VV, APP_W, VM_MAP):
    assert p.exists(), p

vw_car = text(VW / "core/carplay.c")
vv_car = text(VV / "core/carplay.c")
vm_map = text(VM_MAP)
assert "showETA=yes" in vm_map
m = re.search(r"^enum \{ SAFE_X = 192, SAFE_Y = 6, SAFE_W = 256, SAFE_H = 405 \};$", vm_map, re.M)
assert m, "The exact VM/V54 ETA safeArea was not found"
vm_safe = m.group(0)

# Prove that VV's complete carplay.c differs from VW only in the media-key
# comment/function block. No display, route, keyframe or map change is imported.
a = vw_car.index("/* VK: steering wheel play/pause keys.")
b = vw_car.index("/* Two apps on this core", a)
c = vv_car.index("/* VK: steering wheel play/pause keys.")
d = vv_car.index("/* Two apps on this core", c)
expected_car = vw_car[:a] + vv_car[c:d] + vw_car[b:]
assert expected_car == vv_car, "VV carplay.c contains changes outside media_keys"

shutil.copytree(VW, VX)
shutil.copytree(APP_W, APP_X)
shutil.rmtree(VX / "build", ignore_errors=True)
shutil.rmtree(APP_X / "build", ignore_errors=True)

vw_map = text(VW / "core/map.c")
old_safe = "enum { SAFE_X = 128, SAFE_Y = 2, SAFE_W = 384, SAFE_H = 474 };"
assert vw_map.count(old_safe) == 1
expected_map = vw_map.replace(
    old_safe,
    "/* VX: VM/V54 native ETA geometry only; U10 URL and direct showUI stay unchanged. */\n" + vm_safe,
    1,
)
(VX / "core/map.c").write_text(expected_map, encoding="utf-8", newline="")
(VX / "core/carplay.c").write_text(expected_car, encoding="utf-8", newline="")

# Production-source byte gate: everything except these two files is exactly VW.
for p in (VX / "core").rglob("*"):
    if not p.is_file():
        continue
    rel = p.relative_to(VX).as_posix()
    old = VW / rel
    assert old.is_file(), rel
    if rel == "core/map.c":
        assert p.read_bytes() == expected_map.encode("utf-8"), rel
    elif rel == "core/carplay.c":
        assert p.read_bytes() == expected_car.encode("utf-8"), rel
    else:
        assert sha(p) == sha(old), f"Unexpected VW core drift: {rel}"
for p in (VW / "core").rglob("*"):
    if p.is_file():
        assert (VX / p.relative_to(VW)).is_file(), f"Missing core file: {p}"

# U10 identity/showUI remains byte-identical to VW. No VM Right-prime state
# machine, V63 geometry, per-screen URLs or generic keyframe mechanism enters.
for rel in ("core/inside.c", "core/inside.h"):
    assert sha(VX / rel) == sha(VW / rel), rel
all_core = "\n".join(text(p) for p in (VX / "core").rglob("*") if p.is_file() and p.suffix in (".c", ".h"))
assert 'maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes' in all_core
vx_map_text = text(VX / "core/map.c")
assert "rightAligned" not in vx_map_text and "URL_PRIME" not in vx_map_text
for forbidden in (
    "IdentificationInformation", "StartRouteGuidanceUpdates", "iAPSendMessage",
    "route_showui", "altScreenURLs", "forceKeyFrame",
):
    assert forbidden not in all_core, forbidden

# Version identity: all four locations move together; branding/assets stay VW.
conf = text(APP_W / "app.conf")
for old, new in (
    ("ViewProcess     = CarPlayVW.exe", "ViewProcess     = CarPlayVX.exe"),
    ("Version         = 64", "Version         = 65"),
    ("VersionName     = 1.0.4-VW-V64", "VersionName     = 1.0.4-VX-V65"),
):
    assert conf.count(old) == 1, old
    conf = conf.replace(old, new, 1)
(APP_X / "app.conf").write_text(conf, encoding="utf-8", newline="")
qml = text(APP_W / "qml/main.qml")
assert qml.count('appVersion: "VW-V64"') == 1
qml = qml.replace('appVersion: "VW-V64"', 'appVersion: "VX-V65"', 1)
(APP_X / "qml/main.qml").write_text(qml, encoding="utf-8", newline="")

for p in (APP_X).rglob("*"):
    if not p.is_file() or "build" in p.relative_to(APP_X).parts:
        continue
    rel = p.relative_to(APP_X)
    old = APP_W / rel
    assert old.is_file(), rel
    if rel.as_posix() == "app.conf":
        assert text(p) == conf
    elif rel.as_posix() == "qml/main.qml":
        assert text(p) == qml
    else:
        assert sha(p) == sha(old), f"Unexpected app drift: {rel}"

# Start from VW's machine-code harness. Change only the VM safeArea assertion
# and import VV's keyfix function, which additionally proves automatic
# re-application after DiPO loses the in-memory patch.
t0 = text(VW / "tests/test_vp.py")
t1 = text(VV / "tests/test_vt.py")
ka = t0.index("def keyfix():")
kb = t0.index('print("----", CASE)', ka)
va = t1.index("def keyfix():")
vb = t1.index('print("----", CASE)', va)
expected_test = t0[:ka] + t1[va:vb] + t0[kb:]
old_label = 'VK: widened safeArea (128,2,384,474) flush to top/bottom frames, physical 140x105 mm (~116 dpi native smaller glyphs, 4:3 exact)'
new_label = 'VX: VM/V54 native ETA safeArea (192,6,256,405), physical 140x105 mm, U10 identity/showUI unchanged'
assert expected_test.count(old_label) == 1
expected_test = expected_test.replace(old_label, new_label, 1)
assert expected_test.count("(128, 2, 384, 474)") == 1
expected_test = expected_test.replace("(128, 2, 384, 474)", "(192, 6, 256, 405)", 1)
assert "a patch lost by a DiPO restart is re-applied by itself" in expected_test
(VX / "tests/test_vx.py").write_text(expected_test, encoding="utf-8", newline="")

result = {
    "version": "VX/V65",
    "base": "VW/V64 = VK/V52 + U10 displayPanels/initialVideoStreams + direct showUI",
    "production_changes": {
        "core/map.c": "Only VK safeArea (128,2,384,474) -> VM/V54 safeArea (192,6,256,405); U10 URL unchanged",
        "core/carplay.c": "Only VV media_keys comment/function; DiPO restart re-check/re-apply, exact address/word/build guards unchanged",
    },
    "eta_boundary": "Native showETA=yes only. Arrival time and remaining distance are phone/Amap content; no independent car-side fields or self-drawn card.",
    "unchanged_core_files_byte_equal_vw": True,
    "unchanged_app_files_byte_equal_vw": True,
    "source_hashes": {
        rel: sha(VX / rel)
        for rel in ("core/inside.h", "core/inside.c", "core/map.c", "core/carplay.c")
    },
    "test_vx_sha256": sha(VX / "tests/test_vx.py"),
}
(R / "vx_v65_source_receipt.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))
print("VX/V65 SOURCE SCOPE ALL PASSED; no build or real-car claim yet")
