import hashlib
import json
from pathlib import Path

R = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
VW = R / "carplay_core_vw_repo"
VV = R / "carplay_core_vv_repo"
VX = R / "carplay_core_vx_repo"
APP = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VX_App")
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
text = lambda p: Path(p).read_text(encoding="utf-8")

old_comment = "/* VX: VM/V54 native ETA geometry only; U10 URL and direct showUI stay unchanged. */"
new_comment = "/* VX: user-approved VM/V54 ETA y/height + centred 300 px native platter cap; U10 URL/direct showUI unchanged. */"
old_safe = "enum { SAFE_X = 192, SAFE_Y = 6, SAFE_W = 256, SAFE_H = 405 };"
new_safe = "enum { SAFE_X = 128, SAFE_Y = 6, SAFE_W = 384, SAFE_H = 405 };"
map_path = VX / "core/map.c"
s = text(map_path)
assert s.count(old_comment) == 1 and s.count(old_safe) == 1
s = s.replace(old_comment, new_comment, 1).replace(old_safe, new_safe, 1)
map_path.write_text(s, encoding="utf-8", newline="")

# Reconstruct the intended production map from VW, not by accumulating edits.
vw_map = text(VW / "core/map.c")
vk_safe = "enum { SAFE_X = 128, SAFE_Y = 2, SAFE_W = 384, SAFE_H = 474 };"
expected_map = vw_map.replace(vk_safe, new_comment + "\n" + new_safe, 1)
assert s == expected_map, "VX map.c is not exactly VW plus the approved safeArea"
assert 'static const char URL[] = "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes";' in s
assert "URL_PRIME" not in s and "rightAligned" not in s
assert 128 + 384 / 2 == 320 and 6 + 405 == 411
assert max(165, min(384, 300)) == 300 and 405 > 202

# Reconstruct the final ARM harness from VW plus VV's keyfix function.
t0 = text(VW / "tests/test_vp.py")
t1 = text(VV / "tests/test_vt.py")
ka = t0.index("def keyfix():")
kb = t0.index('print("----", CASE)', ka)
va = t1.index("def keyfix():")
vb = t1.index('print("----", CASE)', va)
expected_test = t0[:ka] + t1[va:vb] + t0[kb:]
old_label = 'VK: widened safeArea (128,2,384,474) flush to top/bottom frames, physical 140x105 mm (~116 dpi native smaller glyphs, 4:3 exact)'
new_label = 'VX: approved VM/V54 ETA y/height with centred 300 px native cap (128,6,384,405), physical 140x105 mm, U10 unchanged'
assert expected_test.count(old_label) == 1
expected_test = expected_test.replace(old_label, new_label, 1)
assert expected_test.count("(128, 2, 384, 474)") == 1
expected_test = expected_test.replace("(128, 2, 384, 474)", "(128, 6, 384, 405)", 1)
assert "a patch lost by a DiPO restart is re-applied by itself" in expected_test
(VX / "tests/test_vx.py").write_text(expected_test, encoding="utf-8", newline="")

# Byte gate for every other production file.
for p in (VX / "core").rglob("*"):
    if not p.is_file():
        continue
    rel = p.relative_to(VX).as_posix()
    if rel == "core/map.c":
        assert text(p) == expected_map
    elif rel == "core/carplay.c":
        assert text(p) == text(VV / rel), rel
    else:
        assert sha(p) == sha(VW / rel), f"Unexpected core drift: {rel}"
for rel in ("core/inside.c", "core/inside.h"):
    assert sha(VX / rel) == sha(VW / rel), rel

conf = text(APP / "app.conf")
assert "ViewProcess     = CarPlayVX.exe" in conf
assert "Version         = 65" in conf
assert "VersionName     = 1.0.4-VX-V65" in conf
assert 'appVersion: "VX-V65"' in text(APP / "qml/main.qml")

receipt_path = R / "vx_v65_source_receipt.json"
receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
receipt["production_changes"]["core/map.c"] = "User-approved VM/V54 ETA y=6,h=405 + safeArea x=128,w=384 for centred native clamp(safeW,165,300)=300 px; U10 URL unchanged"
receipt["preview"] = "User approved 300 px ETA width mockup on 2026-12-31; mock distance is not real-car evidence"
receipt["source_hashes"] = {
    rel: sha(VX / rel)
    for rel in ("core/inside.h", "core/inside.c", "core/map.c", "core/carplay.c")
}
receipt["test_vx_sha256"] = sha(VX / "tests/test_vx.py")
receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, ensure_ascii=False, indent=2))
print("VX FINAL APPROVED ETA300 SOURCE GATE PASSED")
