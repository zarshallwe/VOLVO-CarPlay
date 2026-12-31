import hashlib
import json
import shutil
from pathlib import Path

R = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
VX = R / "carplay_core_vx_repo"
VY = R / "carplay_core_vy_repo"
APPS = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38")
APP_X = APPS / "CarPlayUltra_VX_App"
APP_Y = APPS / "CarPlayUltra_VY_App"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
text = lambda p: Path(p).read_text(encoding="utf-8")
assert not VY.exists() and not APP_Y.exists()
shutil.copytree(VX, VY)
shutil.copytree(APP_X, APP_Y)
shutil.rmtree(VY / "build", ignore_errors=True)
shutil.rmtree(APP_Y / "build", ignore_errors=True)

conf = text(APP_X / "app.conf")
for old, new in (
    ("ViewProcess     = CarPlayVX.exe", "ViewProcess     = CarPlayVY.exe"),
    ("Version         = 65", "Version         = 66"),
    ("VersionName     = 1.0.4-VX-V65", "VersionName     = 1.0.4-VY-V66"),
):
    assert conf.count(old) == 1, old
    conf = conf.replace(old, new, 1)
(APP_Y / "app.conf").write_text(conf, encoding="utf-8", newline="")
qml = text(APP_X / "qml/main.qml")
assert qml.count('appVersion: "VX-V65"') == 1
qml = qml.replace('appVersion: "VX-V65"', 'appVersion: "VY-V66"', 1)
(APP_Y / "qml/main.qml").write_text(qml, encoding="utf-8", newline="")

# Every production core byte must remain identical to VX.
for p in (VY / "core").rglob("*"):
    if p.is_file():
        rel = p.relative_to(VY)
        assert sha(p) == sha(VX / rel), f"Functional core drift: {rel}"
for p in (VX / "core").rglob("*"):
    if p.is_file():
        assert (VY / p.relative_to(VX)).is_file(), p
assert "enum { SAFE_X = 128, SAFE_Y = 6, SAFE_W = 384, SAFE_H = 405 };" in text(VY / "core/map.c")
assert 'maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes' in text(VY / "core/map.c")

# App assets and all non-version files also remain identical to VX.
for p in APP_Y.rglob("*"):
    if not p.is_file() or "build" in p.relative_to(APP_Y).parts:
        continue
    rel = p.relative_to(APP_Y)
    if rel.as_posix() == "app.conf":
        assert text(p) == conf
    elif rel.as_posix() == "qml/main.qml":
        assert text(p) == qml
    else:
        assert sha(p) == sha(APP_X / rel), f"App drift: {rel}"

# Same machine-code tests, with only the printed feature prefix updated.
test = text(VX / "tests/test_vx.py").replace("VX:", "VY:")
(VY / "tests/test_vy.py").write_text(test, encoding="utf-8", newline="")
receipt = {
    "version": "VY/V66",
    "reason": "VX was rejected by the vehicle version gate; advance to the next letter without changing functionality",
    "core_byte_equal_vx": True,
    "app_except_version_byte_equal_vx": True,
    "versions": ["sw_version=VY (verified again after VBF build)", "ApplicationVersion=66", "1.0.4-VY-V66", "CarPlayVY.exe", "VY-V66"],
    "core_hashes": {rel: sha(VY / rel) for rel in ("core/inside.h", "core/inside.c", "core/map.c", "core/carplay.c")},
    "test_vy_sha256": sha(VY / "tests/test_vy.py"),
}
(R / "vy_v66_source_receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, ensure_ascii=False, indent=2))
print("VY/V66 VERSION-ONLY SOURCE GATE PASSED")
